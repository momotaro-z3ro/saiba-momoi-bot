import asyncio
from typing import Optional, Sequence

import discord


class WebhookManager:
    def __init__(self, client: discord.Client, name: str):
        self._client = client
        self._name = name
        self._cache: dict[int, discord.Webhook] = {}
        self._lock = asyncio.Lock()

    def _invalidate(self, channel_id: int) -> None:
        self._cache.pop(channel_id, None)

    async def get_or_create(self, channel: discord.TextChannel) -> discord.Webhook:
        cached = self._cache.get(channel.id)
        if cached:
            return cached
        async with self._lock:
            cached = self._cache.get(channel.id)
            if cached:
                return cached
            hooks = await channel.webhooks()
            for hook in hooks:
                if hook.user == self._client.user and hook.name == self._name:
                    self._cache[channel.id] = hook
                    return hook
            hook = await channel.create_webhook(name=self._name, reason="persona webhook")
            self._cache[channel.id] = hook
            return hook

    async def send(
        self,
        channel: discord.TextChannel,
        content: Optional[str],
        username: str,
        avatar_url: Optional[str] = None,
        embeds: Optional[Sequence[discord.Embed]] = None,
    ):
        webhook = await self.get_or_create(channel)
        kwargs = {"content": content or "", "username": username, "wait": True}
        if avatar_url:
            kwargs["avatar_url"] = avatar_url
        if embeds:
            kwargs["embeds"] = list(embeds)
        try:
            return await webhook.send(**kwargs)
        except discord.NotFound:
            # Webhook was deleted or invalidated; recreate once and retry.
            self._invalidate(channel.id)
            webhook = await self.get_or_create(channel)
            return await webhook.send(**kwargs)
