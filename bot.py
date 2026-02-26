import os
from dotenv import load_dotenv
import discord
import random


# .env 読み込みしろよがき　ころすぞ
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN が見つかりません")

# Intents
intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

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
    print("================================")

@client.event
async def on_message(message):
    if message.author.bot:
        return

    content = message.content

    for triggers, replies in TRIGGER_REPLY_MAP.items():
        if any(word in content for word in triggers):
            reply = random.choice(replies)
            await message.channel.send(reply)
            break


# 起動
client.run(TOKEN)


##　めちゃくちゃのどがイタインデスヨ！ 
## nodoitai