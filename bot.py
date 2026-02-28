import os
from dotenv import load_dotenv
import discord
import random
import time
import socket
from datetime import datetime, timezone


# .env 読み込みしろよがき　ころすぞ
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN が見つかりません")

# Intents
intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

SEEN_TTL_SECONDS = 60
_seen_message_ids = {}


def is_duplicate_message(message_id: int) -> bool:
    now = time.monotonic()

    # Keep only recent message IDs to avoid unbounded growth.
    for mid, seen_at in list(_seen_message_ids.items()):
        if now - seen_at > SEEN_TTL_SECONDS:
            _seen_message_ids.pop(mid, None)

    if message_id in _seen_message_ids:
        return True

    _seen_message_ids[message_id] = now
    return False

# ===== トリガーと返信の対応表 =====
TRIGGER_REPLY_MAP = {
    (
        "イキスギィ",
        "イクイク",
        "ンアーッ",
        "枕がデカすぎます",
    ): [
        "アリス 淫夢はもうやめなって！ キヴォトスでは淫夢ごっこは恥ずかしいんだよ！",
    ],

    (
        "バッチェ冷えてますよ",
        "淫夢はキヴォトスで流行ってる",
        "はっきりわかんですね",
    ): [
        "やめなって言ってるでしょ!!",
    ],

    (
        "モモイ",
        "才羽",
        "saiba",
        "momoi",
        "ﾓﾓｲ",
    ): [
        "ブルーアーカイブ！",
        "これから、すっごく面白い物語が始まるよ！",
        "ゲーム～ゲーム～ゲームがやりたい～",
        "やった！クリア！！",
        "おかえり、先生！早く任務を始めよう！",
    ],

    (
        "アリス",
        "天童",
        "arisu",
        "tendou",
    ): [
        "ｷｳﾞｫﾄｽのﾎﾓｶﾞｷ",
    ],

    (
        "暇人",
    ): [
        "ｸｿｶﾞｷ",
    ],

    (
        "もぜろ",
        "mozero",
    ): [
        "モモイ知ってます！神武以来の大天才2です！",
    ],
}


@client.event
async def on_ready():
    print("================================")
    print(f"Logged in as: {client.user}")
    print("Bot is ONLINE")
    print(
        f"[ready] pid={os.getpid()} host={socket.gethostname()} "
        f"ws={client.latency * 1000:.1f} ms"
    )
    print("================================")

@client.event
async def on_message(message):
    if message.author.bot:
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

    content = message.content

    for triggers, replies in TRIGGER_REPLY_MAP.items():
        if any(word in content for word in triggers):
            reply = random.choice(replies)
            send_t0 = time.perf_counter()
            await message.channel.send(reply)
            t1 = time.perf_counter()
            print(
                f"[send] id={message.id} api={(t1 - send_t0) * 1000:.1f} ms "
                f"total={(t1 - t0) * 1000:.1f} ms"
            )
            break


# 起動
client.run(TOKEN)


##　めちゃくちゃのどがイタインデスヨ！ 
## nodoitai
