import os
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import discord
from discord import app_commands
from dotenv import load_dotenv

from app.config import (
    BOT_WEBHOOK_NAME,
    DATABASE_PATH,
    DEFAULT_PERSONA_KEY,
    PERSONAS,
    PERSONA_CACHE_TTL_SECONDS,
    WEB_DASHBOARD_URL,
    BOND_EVENT_DELTAS,
    BOND_EVENT_COOLDOWNS,
    BOND_LEVEL_STEP,
)
from infra.db import Database
from infra.webhook_manager import WebhookManager
from services.persona_service import PersonaService, Reply
from services.bond_service import BondService, CooldownStore


SEEN_TTL_SECONDS = 60
_seen_message_ids = {}


@dataclass
class AppState:
    db: Database
    webhook_manager: WebhookManager
    persona_service: PersonaService
    bond_service: BondService


def is_duplicate_message(message_id: int) -> bool:
    now = time.monotonic()

    for mid, seen_at in list(_seen_message_ids.items()):
        if now - seen_at > SEEN_TTL_SECONDS:
            _seen_message_ids.pop(mid, None)

    if message_id in _seen_message_ids:
        return True

    _seen_message_ids[message_id] = now
    return False


def build_embeds(reply: Reply) -> list[discord.Embed]:
    if not reply.media_url:
        return []
    embed = discord.Embed()
    embed.set_image(url=reply.media_url)
    return [embed]


load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is not set")

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

state: Optional[AppState] = None


@client.event
async def on_ready():
    global state
    if state is None:
        db = Database(DATABASE_PATH)
        await db.connect()
        await db.init_schema()

        persona_service = PersonaService(
            PERSONAS,
            db,
            DEFAULT_PERSONA_KEY,
            cache_ttl_seconds=PERSONA_CACHE_TTL_SECONDS,
        )
        webhook_manager = WebhookManager(client, BOT_WEBHOOK_NAME)
        bond_service = BondService(
            db,
            BOND_EVENT_DELTAS,
            BOND_EVENT_COOLDOWNS,
            BOND_LEVEL_STEP,
            CooldownStore(),
        )

        state = AppState(
            db=db,
            webhook_manager=webhook_manager,
            persona_service=persona_service,
            bond_service=bond_service,
        )

    await tree.sync()

    print("================================")
    print(f"Logged in as: {client.user}")
    print("Bot is ONLINE")
    print(
        f"[ready] pid={os.getpid()} host={socket.gethostname()} "
        f"ws={client.latency * 1000:.1f} ms"
    )
    print("================================")


@client.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if not message.guild:
        return

    if not isinstance(message.channel, discord.TextChannel):
        return

    t0 = time.perf_counter()
    queue_delay_ms = (
        datetime.now(timezone.utc) - message.created_at
    ).total_seconds() * 1000
    is_dup = is_duplicate_message(message.id)

    print(
        f"[recv] id={message.id} dup={is_dup} pid={os.getpid()} "
        f"host={socket.gethostname()} ws={client.latency * 1000:.1f} ms "
        f"queue={queue_delay_ms:.1f} ms"
    )

    if is_dup:
        return

    if state is None:
        return

    persona = await state.persona_service.match(message.guild.id, message.content)
    if not persona:
        return

    reply = state.persona_service.pick_reply(persona)
    embeds = build_embeds(reply)
    send_t0 = time.perf_counter()
    try:
        await state.webhook_manager.send(
            message.channel,
            reply.content,
            persona.display_name,
            persona.avatar_url,
            embeds=embeds,
        )
    except discord.Forbidden:
        await message.channel.send(reply.content or "", embeds=embeds)

    await state.bond_service.apply_event(
        user_id=message.author.id,
        character=persona.key,
        event_type="message",
        channel_id=message.channel.id,
    )

    t1 = time.perf_counter()
    print(
        f"[send] id={message.id} api={(t1 - send_t0) * 1000:.1f} ms "
        f"total={(t1 - t0) * 1000:.1f} ms"
    )


@tree.command(name="say")
@app_commands.describe(character="persona key", message="message to send")
async def say(interaction: discord.Interaction, character: str, message: str):
    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message(
            "This command is only available in text channels.",
            ephemeral=True,
        )
        return

    if state is None:
        await interaction.response.send_message("Bot is not ready yet.", ephemeral=True)
        return

    if not interaction.guild_id:
        await interaction.response.send_message(
            "This command is only available in guilds.",
            ephemeral=True,
        )
        return

    persona = await state.persona_service.get_by_key(
        interaction.guild_id,
        character.lower(),
    )
    if not persona:
        await interaction.response.send_message(
            f"Unknown persona: {character}",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    reply = Reply(content=message, media_url=None, media_type=None, weight=1)
    embeds = build_embeds(reply)
    try:
        await state.webhook_manager.send(
            interaction.channel,
            reply.content,
            persona.display_name,
            persona.avatar_url,
            embeds=embeds,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "Missing Manage Webhooks permission in this channel.",
            ephemeral=True,
        )
        return

    await state.bond_service.apply_event(
        user_id=interaction.user.id,
        character=persona.key,
        event_type="message",
        channel_id=interaction.channel.id,
    )

    await interaction.followup.send("Sent.", ephemeral=True)


@tree.command(name="help", description="使い方を表示します")
async def help_command(interaction: discord.Interaction):
    description = (
        "・メッセージにキャラ名を含めると、その人格で返信します。\n"
        "・/say で人格を指定して発言できます。\n"
        "・/setting からダッシュボードを開けます。"
    )
    embed = discord.Embed(title="ペルソナBot 使い方", description=description)
    embed.add_field(
        name="例",
        value="`arisu こんにちは` / `/say arisu こんにちは`",
        inline=False,
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@tree.command(name="setting", description="設定用ダッシュボードを開きます")
async def setting(interaction: discord.Interaction):
    view = discord.ui.View()
    view.add_item(
        discord.ui.Button(
            label="ダッシュボードを開く",
            url=WEB_DASHBOARD_URL,
        )
    )
    await interaction.response.send_message(
        "ダッシュボードはこちらから開けます。",
        view=view,
        ephemeral=True,
    )


def run():
    client.run(TOKEN)
