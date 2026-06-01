#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import logging
import sqlite3
import re
import json
from datetime import datetime
from typing import Optional, Dict, Tuple
from telegram.constants import ParseMode
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    filters, ContextTypes, ConversationHandler
)

# ========== ᴄᴏɴꜰɪɢ ==========
BOT_TOKEN = "8661647764:AAEb2KNTUkGvXBFJXlVjNaHAoE8dplR0yBs"          # ʏᴏᴜʀ ʙᴏᴛ ᴛᴏᴋᴇɴ ꜰʀᴏᴍ @ʙᴏᴛꜰᴀᴛʜᴇʀ
OWNER_ID = 7728424218                      # @ʏᴏʀɪᴄʜɪɪᴘʀɪᴍᴇ
REQUIRED_CHANNEL = "@YoriFederation"       # ᴄʜᴀɴɴᴇʟ ᴛᴏ ꜰᴏʀᴄᴇ ᴊᴏɪɴ
CHANNEL_URL = "https://t.me/YoriFederation"
IMAGE_URL = "https://files.catbox.moe/4f8407.jpg"

# 🔥 ᴍᴇꜱꜱᴀɢᴇ ᴇꜰꜰᴇᴄᴛ ɪᴅ (ꜰᴜʟʟ-ꜱᴄʀᴇᴇɴ ꜰɪʀᴇ)
FIRE_EFFECT_ID = "5104841245755180586"

# ᴘʀᴏꜰᴀɴɪᴛʏ ʙʟᴀᴄᴋʟɪꜱᴛ
PROFANITY_LIST = [
    "madarchot", "teri maa ki chut", "tmkc", "sex", "sexy", "fuck", "kill",
    "randi", "rand", "miya khalifa", "chod dunga", "sod dunga", "lawri", "lawra"
]

# ========== ᴅᴀᴛᴀʙᴀꜱᴇ ꜱᴇᴛᴜᴘ ==========
DB_PATH = "bot_data.db"

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            user_id INTEGER PRIMARY KEY,
            state TEXT,
            temp_data TEXT,
            menu_level TEXT DEFAULT 'main',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message_type TEXT NOT NULL,
            content TEXT,
            file_id TEXT,
            caption TEXT,
            timestamp TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS forwarded_msgs (
            user_id INTEGER PRIMARY KEY,
            owner_msg_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    conn.close()
    logging.info("📦 ᴅᴀᴛᴀʙᴀꜱᴇ ɪɴɪᴛɪᴀʟɪᴢᴇᴅ.")

# ========== ʜᴇʟᴘᴇʀ ꜰᴜɴᴄᴛɪᴏɴꜱ ==========
def upsert_user(user_id: int, username: Optional[str], first_name: str, last_name: str = None):
    conn = get_db()
    cur = conn.cursor()
    now = datetime.now().isoformat()
    cur.execute("""
        INSERT INTO users (user_id, username, first_name, last_name, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_name = excluded.last_name,
            updated_at = excluded.updated_at
    """, (user_id, username, first_name, last_name, now, now))
    conn.commit()
    conn.close()

def set_conversation(user_id: int, state: str = None, temp_data: Dict = None, menu_level: str = None):
    conn = get_db()
    cur = conn.cursor()
    now = datetime.now().isoformat()
    if state is None and temp_data is None and menu_level is None:
        cur.execute("DELETE FROM conversations WHERE user_id = ?", (user_id,))
    else:
        existing = cur.execute("SELECT 1 FROM conversations WHERE user_id = ?", (user_id,)).fetchone()
        if existing:
            if state is not None:
                cur.execute("UPDATE conversations SET state = ?, updated_at = ? WHERE user_id = ?", (state, now, user_id))
            if menu_level is not None:
                cur.execute("UPDATE conversations SET menu_level = ?, updated_at = ? WHERE user_id = ?", (menu_level, now, user_id))
            if temp_data is not None:
                cur.execute("UPDATE conversations SET temp_data = ?, updated_at = ? WHERE user_id = ?", (json.dumps(temp_data), now, user_id))
        else:
            cur.execute("""
                INSERT INTO conversations (user_id, state, temp_data, menu_level, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, state, json.dumps(temp_data or {}), menu_level or 'main', now, now))
    conn.commit()
    conn.close()

def get_conversation(user_id: int) -> Tuple[Optional[str], Optional[Dict], Optional[str]]:
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT state, temp_data, menu_level FROM conversations WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    if row:
        return row[0], json.loads(row[1]) if row[1] else None, row[2]
    return None, None, None

def set_forwarded(user_id: int, owner_msg_id: int):
    conn = get_db()
    cur = conn.cursor()
    now = datetime.now().isoformat()
    cur.execute("""
        INSERT INTO forwarded_msgs (user_id, owner_msg_id, timestamp)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET owner_msg_id = excluded.owner_msg_id, timestamp = excluded.timestamp
    """, (user_id, owner_msg_id, now))
    conn.commit()
    conn.close()

def get_forwarded(user_id: int) -> Optional[int]:
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT owner_msg_id FROM forwarded_msgs WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return row[0] if row else None

def delete_forwarded(user_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM forwarded_msgs WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def store_message(user_id: int, msg_type: str, content: str = None, file_id: str = None, caption: str = None):
    conn = get_db()
    cur = conn.cursor()
    now = datetime.now().isoformat()
    cur.execute("""
        INSERT INTO messages (user_id, message_type, content, file_id, caption, timestamp)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, msg_type, content, file_id, caption, now))
    conn.commit()
    conn.close()

async def is_member(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id=REQUIRED_CHANNEL, user_id=user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False

# ========== ᴍᴇɴᴜ ᴋᴇʏʙᴏᴀʀᴅꜱ ==========
def main_keyboard():
    # Get bot username dynamically (or hardcode)
    bot_username = "YoriRobot"  # Apna bot ka username daalo, e.g., "yorianimebot"
    say_deep_link = f"https://t.me/{bot_username}?start=say"
    
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📨 sᴇɴᴅ ᴍᴇꜱꜱᴀɢᴇ", url=say_deep_link)],  # ← YE LINK BAN GAYA
        [InlineKeyboardButton("❓ ʜᴇʟᴘ", callback_data="help_menu")],
        [InlineKeyboardButton("🆘 ꜱᴜᴘᴘᴏʀᴛ", url="https://t.me/YoriFederation"),
         InlineKeyboardButton("👑 ᴍʏ ʟᴏʀᴅ", url="https://t.me/yorichiiprime")],
        [InlineKeyboardButton("💬 ᴄʜᴀᴛᴛɪɴɢ", url="https://t.me/youryori7")]
    ])

def help_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="main_menu")]])

def cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ ᴄᴀɴᴄᴇʟ", callback_data="cancel_collection")]])

def send_edit_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ sᴇɴᴅ", callback_data="confirm_send"),
         InlineKeyboardButton("✏️ ᴇᴅɪᴛ", callback_data="confirm_edit")]
    ])

# ========== ᴄᴏʀᴇ ꜰʟᴏᴡ ==========
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    # ✅ NEW: Handle deep link ?start=say
    if context.args:
        payload = context.args[0]
        if payload == "say":
            # Run say command directly without showing welcome
            await say_command(update, context)
            return

    if not await is_member(context, user_id):
        keyboard = [[InlineKeyboardButton("🔗 ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ", url=CHANNEL_URL)]]
        await update.message.reply_text(
            f"⚠️ ᴘʟᴇᴀꜱᴇ ᴊᴏɪɴ {REQUIRED_CHANNEL} ᴛᴏ ᴜꜱᴇ ᴛʜɪꜱ ʙᴏᴛ.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    upsert_user(user_id, user.username, user.first_name, user.last_name)

    # ꜰᴜʟʟ-ꜱᴄʀᴇᴇɴ ꜰɪʀᴇ ᴇꜰꜰᴇᴄᴛ – ᴀ ᴛᴇᴍᴘᴏʀᴀʀʏ ᴍᴇꜱꜱᴀɢᴇ ᴡɪᴛʜ ᴇꜰꜰᴇᴄᴛ ɪᴅ
    effect_msg = await context.bot.send_message(
        chat_id=user_id,
        text="Hello!",
        message_effect_id=FIRE_EFFECT_ID
    )
    await asyncio.sleep(1.5)
    await effect_msg.delete()

    # ᴡᴇʟᴄᴏᴍᴇ ᴍᴇꜱꜱᴀɢᴇ ᴡɪᴛʜ ɪᴍᴀɢᴇ
    await context.bot.send_photo(
        chat_id=user_id,
        photo=IMAGE_URL,
        caption=(
            "🔥 **ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ʏᴏʀɪ'ꜱ ᴘᴇʀꜱᴏɴᴀʟ ᴍᴇꜱꜱᴇɴɢᴇʀ ʙᴏᴛ!** 🔥\n\n"
            "▫️ **ʜᴏᴡ ᴛᴏ ᴜꜱᴇ**\n"
            "• ᴜꜱᴇ `/say` ᴛᴏ ꜱᴇɴᴅ ᴀ ᴘʀɪᴠᴀᴛᴇ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴛʜᴇ ᴀᴅᴍɪɴ.\n"
            "• ʏᴏᴜ ᴄᴀɴ ꜱᴇɴᴅ ᴛᴇxᴛ, ᴘʜᴏᴛᴏ, ᴠɪᴅᴇᴏ, ꜰɪʟᴇ, ᴀᴜᴅɪᴏ ᴏʀ ᴠᴏɪᴄᴇ.\n"
            "• ʏᴏᴜ ᴡɪʟʟ ʀᴇᴄᴇɪᴠᴇ ᴀ ʀᴇᴘʟʏ ɪꜰ ᴛʜᴇ ᴀᴅᴍɪɴ ᴄʜᴏᴏꜱᴇꜱ ᴛᴏ ʀᴇꜱᴘᴏɴᴅ.\n\n"
            "▫️ **ɴᴏᴛᴇ**\n"
            "<tg-spoiler>ꜱᴏʀʀʏ ꜰᴏʀ ᴛʜᴇ ᴇᴀʀʟʏ ꜰᴏʀᴄᴇ ᴊᴏɪɴ 🙂</tg-spoiler>"
        ),
        reply_markup=main_keyboard(),
        parse_mode=ParseMode.HTML
    )

async def say_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    if not await is_member(context, user_id):
        keyboard = [[InlineKeyboardButton("🔗 ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ", url=CHANNEL_URL)]]
        await update.message.reply_text(
            f"⚠️ ᴘʟᴇᴀꜱᴇ ᴊᴏɪɴ {REQUIRED_CHANNEL} ꜰɪʀꜱᴛ.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    state, _, _ = get_conversation(user_id)
    if state == "awaiting":
        await update.message.delete()
        await update.effective_chat.send_message(
            "⚠️ ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ʜᴀᴠᴇ ᴀɴ ᴀᴄᴛɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇ. ᴘʟᴇᴀꜱᴇ ꜰɪɴɪꜱʜ ᴏʀ ᴄᴀɴᴄᴇʟ ɪᴛ.",
            reply_markup=cancel_keyboard()
        )
        return

    set_conversation(user_id, state="awaiting", temp_data={}, menu_level="collection")
    await update.message.reply_text(
        "✨ ᴘʟᴇᴀꜱᴇ ꜱᴇɴᴅ ᴛʜᴇ ᴍᴇꜱꜱᴀɢᴇ ʏᴏᴜ ᴡᴀɴᴛ ᴛᴏ ꜱᴇɴᴅ ᴛᴏ ᴛʜᴇ ᴀᴅᴍɪɴ:\n\n"
        "(ʏᴏᴜ ᴄᴀɴ ꜱᴇɴᴅ ᴛᴇxᴛ, ᴘʜᴏᴛᴏ, ᴠɪᴅᴇᴏ, ᴅᴏᴄᴜᴍᴇɴᴛ, ᴀᴜᴅɪᴏ ᴏʀ ᴠᴏɪᴄᴇ)",
        reply_markup=cancel_keyboard()
    )

async def collect_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    if not await is_member(context, user_id):
        keyboard = [[InlineKeyboardButton("🔗 ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ", url=CHANNEL_URL)]]
        await update.message.reply_text(
            f"⚠️ ᴘʟᴇᴀꜱᴇ ᴊᴏɪɴ {REQUIRED_CHANNEL} ᴛᴏ ᴄᴏɴᴛɪɴᴜᴇ.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    state, temp_data, _ = get_conversation(user_id)
    if state != "awaiting":
        return

    # ᴘʀᴏꜰᴀɴɪᴛʏ ꜰɪʟᴛᴇʀ
    text_to_check = (update.message.text or update.message.caption or "")
    for bad in PROFANITY_LIST:
        if re.search(rf"\b{re.escape(bad)}\b", text_to_check, re.IGNORECASE):
            await update.message.reply_text(
                "⚠️ ʏᴏᴜʀ ᴍᴇꜱꜱᴀɢᴇ ᴄᴏɴᴛᴀɪɴꜱ ᴡᴏʀᴅꜱ ᴛʜᴀᴛ ᴠɪᴏʟᴀᴛᴇ @ʏᴏʀɪꜰᴇᴅᴇʀᴀᴛɪᴏɴ ᴘᴏʟɪᴄʏ.\n\n"
                "ᴘʟᴇᴀꜱᴇ ᴜꜱᴇ /ꜱᴀʏ ᴀɢᴀɪɴ ᴡɪᴛʜ ᴀ ᴘʀᴏᴘᴇʀ ᴍᴇꜱꜱᴀɢᴇ."
            )
            return

    msg = update.message
    if msg.text:
        msg_type = "text"
        content = msg.text
        file_id = None
        caption = None
    elif msg.photo:
        msg_type = "photo"
        content = None
        file_id = msg.photo[-1].file_id
        caption = msg.caption
    elif msg.video:
        msg_type = "video"
        content = None
        file_id = msg.video.file_id
        caption = msg.caption
    elif msg.document:
        msg_type = "document"
        content = None
        file_id = msg.document.file_id
        caption = msg.caption
    elif msg.audio:
        msg_type = "audio"
        content = None
        file_id = msg.audio.file_id
        caption = msg.caption
    elif msg.voice:
        msg_type = "voice"
        content = None
        file_id = msg.voice.file_id
        caption = None
    else:
        await update.message.reply_text("❌ ᴜɴꜱᴜᴘᴘᴏʀᴛᴇᴅ ᴍᴇꜱꜱᴀɢᴇ ᴛʏᴘᴇ.")
        return

    temp_data["type"] = msg_type
    temp_data["content"] = content
    temp_data["file_id"] = file_id
    temp_data["caption"] = caption
    set_conversation(user_id, state="awaiting", temp_data=temp_data, menu_level="collection")

    preview = content[:100] + "..." if msg_type == "text" and len(content) > 100 else msg_type.upper()
    if caption and msg_type != "text":
        preview += f" (ᴄᴀᴘᴛɪᴏɴ: {caption[:50]})"

    await update.message.reply_text(
        f"📬 ʏᴏᴜʀ ᴍᴇꜱꜱᴀɢᴇ ɪꜱ ʀᴇᴀᴅʏ!\n\n"
        f"📝 ᴘʀᴇᴠɪᴇᴡ: {preview}\n\n"
        f"✅ sᴇɴᴅ – ꜰᴏʀᴡᴀʀᴅ ᴛᴏ ᴀᴅᴍɪɴ\n"
        f"✏️ ᴇᴅɪᴛ – ꜱᴛᴀʀᴛ ᴏᴠᴇʀ",
        reply_markup=send_edit_keyboard()
    )

async def confirm_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    _, temp_data, _ = get_conversation(user_id)
    if not temp_data:
        await query.edit_message_text("❌ ɴᴏ ᴍᴇꜱꜱᴀɢᴇ ꜰᴏᴜɴᴅ. ᴜꜱᴇ /ꜱᴀʏ ᴀɢᴀɪɴ.")
        set_conversation(user_id, None)
        return

    store_message(
        user_id=user_id,
        msg_type=temp_data["type"],
        content=temp_data.get("content"),
        file_id=temp_data.get("file_id"),
        caption=temp_data.get("caption")
    )

    username = query.from_user.username or query.from_user.first_name
    header = (
        f"😁 ɴᴇᴡ ᴍᴇꜱꜱᴀɢᴇ ꜰʀᴏᴍ ᴜꜱᴇʀ!\n\n"
        f"👤 ᴜꜱᴇʀ: @{username}\n"
        f"🆔 ɪᴅ: `{user_id}`\n"
        f"⏰ ᴛɪᴍᴇ: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )

    owner_msg_id = None
    try:
        t = temp_data["type"]
        if t == "text":
            sent = await context.bot.send_message(OWNER_ID, header + f"📝 ᴍᴇꜱꜱᴀɢᴇ:\n{temp_data['content']}")
        elif t == "photo":
            if temp_data.get("caption"):
                await context.bot.send_message(OWNER_ID, header + f"📝 ᴄᴀᴘᴛɪᴏɴ: {temp_data['caption']}")
            sent = await context.bot.send_photo(OWNER_ID, temp_data["file_id"])
        elif t == "video":
            if temp_data.get("caption"):
                await context.bot.send_message(OWNER_ID, header + f"📝 ᴄᴀᴘᴛɪᴏɴ: {temp_data['caption']}")
            sent = await context.bot.send_video(OWNER_ID, temp_data["file_id"])
        elif t == "document":
            if temp_data.get("caption"):
                await context.bot.send_message(OWNER_ID, header + f"📝 ᴄᴀᴘᴛɪᴏɴ: {temp_data['caption']}")
            sent = await context.bot.send_document(OWNER_ID, temp_data["file_id"])
        elif t == "audio":
            if temp_data.get("caption"):
                await context.bot.send_message(OWNER_ID, header + f"📝 ᴄᴀᴘᴛɪᴏɴ: {temp_data['caption']}")
            sent = await context.bot.send_audio(OWNER_ID, temp_data["file_id"])
        else:  # voice
            sent = await context.bot.send_voice(OWNER_ID, temp_data["file_id"])
        owner_msg_id = sent.message_id
    except Exception as e:
        logging.error(f"ꜰᴏʀᴡᴀʀᴅ ᴇʀʀᴏʀ: {e}")
        await query.edit_message_text("❌ ꜰᴀɪʟᴇᴅ ᴛᴏ ꜰᴏʀᴡᴀʀᴅ. ᴘʟᴇᴀꜱᴇ ᴛʀʏ ᴀɢᴀɪɴ ʟᴀᴛᴇʀ.")
        set_conversation(user_id, None)
        return

    if owner_msg_id:
        set_forwarded(user_id, owner_msg_id)

    set_conversation(user_id, None)
    await query.edit_message_text("✅ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇɴᴛ ᴛᴏ ᴛʜᴇ ᴀᴅᴍɪɴ!\n\nʏᴏᴜ ᴄᴀɴ ꜱᴇɴᴅ ᴀɴᴏᴛʜᴇʀ ᴜꜱɪɴɢ /ꜱᴀʏ.")

async def confirm_edit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    set_conversation(user_id, None)
    await query.edit_message_text("✏️ ᴏᴋᴀʏ, ꜱᴇɴᴅ ʏᴏᴜʀ ɴᴇᴡ ᴍᴇꜱꜱᴀɢᴇ ᴡɪᴛʜ /ꜱᴀʏ.")
    await say_command(update, context)

async def cancel_collection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    set_conversation(user_id, None)
    await query.edit_message_text("❌ ᴄᴏʟʟᴇᴄᴛɪᴏɴ ᴄᴀɴᴄᴇʟʟᴇᴅ. ʏᴏᴜ ᴄᴀɴ ꜱᴛᴀʀᴛ ᴀɢᴀɪɴ ᴡɪᴛʜ /ꜱᴀʏ.")

# ========== ᴏᴡɴᴇʀ ᴄᴏᴍᴍᴀɴᴅꜱ ==========
async def reply_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != OWNER_ID:
        await update.message.reply_text("❌ ᴘᴇʀᴍɪꜱꜱɪᴏɴ ᴅᴇɴɪᴇᴅ.")
        return

    if not context.args:
        await update.message.reply_text("ᴜꜱᴀɢᴇ: `/ʀᴇᴘʟʏ @ᴜꜱᴇʀɴᴀᴍᴇ ᴍᴇꜱꜱᴀɢᴇ`", parse_mode="Markdown")
        return

    username = context.args[0].lstrip("@")
    reply_text = " ".join(context.args[1:])
    if not reply_text:
        await update.message.reply_text("ᴘʟᴇᴀꜱᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ꜱᴇɴᴅ.")
        return

    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT user_id FROM users WHERE LOWER(username) = ?", (username.lower(),)).fetchone()
    conn.close()
    if not row:
        await update.message.reply_text(f"❌ ᴜꜱᴇʀ @{username} ɴᴏᴛ ꜰᴏᴜɴᴅ.")
        return

    target_id = row[0]
    try:
        await context.bot.send_message(target_id, f"📨 ᴀᴅᴍɪɴ ʀᴇᴘʟɪᴇᴅ:\n\n{reply_text}")
        await update.message.reply_text(f"✅ ʀᴇᴘʟʏ ꜱᴇɴᴛ ᴛᴏ @{username}.")

        # ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇ ꜰᴏʀᴡᴀʀᴅᴇᴅ ᴍᴇꜱꜱᴀɢᴇ
        fwd_id = get_forwarded(target_id)
        if fwd_id:
            try:
                await context.bot.delete_message(OWNER_ID, fwd_id)
                delete_forwarded(target_id)
            except Exception:
                pass
        await update.message.delete()
    except Exception as e:
        await update.message.reply_text(f"❌ ꜰᴀɪʟᴇᴅ: {e}")

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    conn = get_db()
    cur = conn.cursor()
    total_users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_msgs = cur.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    conn.close()
    await update.message.reply_text(f"📊 *ʙᴏᴛ ꜱᴛᴀᴛɪꜱᴛɪᴄꜱ*\n\n👥 ᴛᴏᴛᴀʟ ᴜꜱᴇʀꜱ: {total_users}\n💬 ᴛᴏᴛᴀʟ ᴍᴇꜱꜱᴀɢᴇꜱ: {total_msgs}", parse_mode="Markdown")

# ========== ɪɴʟɪɴᴇ ɴᴀᴠɪɢᴀᴛɪᴏɴ ==========
async def main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    if not await is_member(context, user_id):
        await query.edit_message_text(f"⚠️ ᴘʟᴇᴀꜱᴇ ᴊᴏɪɴ {REQUIRED_CHANNEL} ꜰɪʀꜱᴛ.")
        return
    await query.edit_message_caption(
        caption=(
            "🔥 **ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ʏᴏʀɪ'ꜱ ᴘᴇʀꜱᴏɴᴀʟ ᴍᴇꜱꜱᴇɴɢᴇʀ ʙᴏᴛ!** 🔥\n\n"
            "▫️ **ʜᴏᴡ ᴛᴏ ᴜꜱᴇ**\n"
            "• ᴜꜱᴇ `/ꜱᴀʏ` ᴛᴏ ꜱᴇɴᴅ ᴀ ᴘʀɪᴠᴀᴛᴇ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴛʜᴇ ᴀᴅᴍɪɴ.\n"
            "• ʏᴏᴜ ᴄᴀɴ ꜱᴇɴᴅ ᴛᴇxᴛ, ᴘʜᴏᴛᴏ, ᴠɪᴅᴇᴏ, ꜰɪʟᴇ, ᴀᴜᴅɪᴏ ᴏʀ ᴠᴏɪᴄᴇ.\n"
            "• ʏᴏᴜ ᴡɪʟʟ ʀᴇᴄᴇɪᴠᴇ ᴀ ʀᴇᴘʟʏ ɪꜰ ᴛʜᴇ ᴀᴅᴍɪɴ ᴄʜᴏᴏꜱᴇꜱ ᴛᴏ ʀᴇꜱᴘᴏɴᴅ.\n\n"
            "▫️ **ɴᴏᴛᴇ**\n"
            "<tg-spoiler>ꜱᴏʀʀʏ ꜰᴏʀ ᴛʜᴇ ᴇᴀʀʟʏ ꜰᴏʀᴄᴇ ᴊᴏɪɴ 🙂</tg-spoiler>"
        ),
        reply_markup=main_keyboard(),
        parse_mode=ParseMode.HTML
    )

async def help_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_caption(
        caption=(
            "❓ **ʜᴇʟᴘ ᴍᴇɴᴜ**\n\n"
            "📌 **ʜᴏᴡ ᴛᴏ ꜱᴇɴᴅ ᴀ ᴍᴇꜱꜱᴀɢᴇ**\n"
            "1️⃣ ᴛʏᴘᴇ `/ꜱᴀʏ`\n"
            "2️⃣ ꜱᴇɴᴅ ʏᴏᴜʀ ᴍᴇꜱꜱᴀɢᴇ (ᴛᴇxᴛ, ᴘʜᴏᴛᴏ, ᴇᴛᴄ.)\n"
            "3️⃣ ʀᴇᴠɪᴇᴡ ᴀɴᴅ ᴄʟɪᴄᴋ ✅ sᴇɴᴅ\n\n"
            "📌 **ᴡʜᴀᴛ ɪꜰ ɪ ᴍᴀᴋᴇ ᴀ ᴍɪꜱᴛᴀᴋᴇ?**\n"
            "• ᴄʟɪᴄᴋ ✏️ ᴇᴅɪᴛ ᴛᴏ ꜱᴛᴀʀᴛ ᴏᴠᴇʀ.\n"
            "• ᴜꜱᴇ /ꜱᴀʏ ᴀɢᴀɪɴ ᴛᴏ ꜱᴇɴᴅ ᴀɴᴏᴛʜᴇʀ.\n\n"
            "📌 **ᴅᴏ ʏᴏᴜ ʀᴇᴀᴅ ᴇᴠᴇʀʏᴛʜɪɴɢ?**\n"
            "ʏᴇꜱ, ᴇᴠᴇʀʏ ᴍᴇꜱꜱᴀɢᴇ ɪꜱ ꜰᴏʀᴡᴀʀᴅᴇᴅ, ʙᴜᴛ ᴀ ʀᴇᴘʟʏ ɪꜱ ɴᴏᴛ ɢᴜᴀʀᴀɴᴛᴇᴇᴅ.\n\n"
            "🔙 ᴜꜱᴇ ᴛʜᴇ ʙᴀᴄᴋ ʙᴜᴛᴛᴏɴ ᴛᴏ ʀᴇᴛᴜʀɴ."
        ),
        reply_markup=help_keyboard(),
        parse_mode="Markdown"
    )

async def run_say_command_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    # Delete the button message to keep chat clean
    try:
        await query.message.delete()
    except:
        pass
    # Call say_command directly
    await say_command(update, context)

# ========== ᴍᴀɪɴ ==========
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("say", say_command))
    app.add_handler(CommandHandler("reply", reply_command))
    app.add_handler(CommandHandler("stats", stats_command))

    app.add_handler(CallbackQueryHandler(main_menu_callback, pattern="^main_menu$"))
    app.add_handler(CallbackQueryHandler(help_menu_callback, pattern="^help_menu$"))
    app.add_handler(CallbackQueryHandler(run_say_command_callback, pattern="^run_say_command$"))
    app.add_handler(CallbackQueryHandler(cancel_collection, pattern="^cancel_collection$"))
    app.add_handler(CallbackQueryHandler(confirm_send, pattern="^confirm_send$"))
    app.add_handler(CallbackQueryHandler(confirm_edit, pattern="^confirm_edit$"))

    app.add_handler(MessageHandler(
        filters.TEXT | filters.PHOTO | filters.VIDEO | filters.Document.ALL | filters.AUDIO | filters.VOICE,
        collect_message
    ))

    logging.info("🚀 ʙᴏᴛ ɪꜱ ʀᴜɴɴɪɴɢ...")
    app.run_polling()

if __name__ == "__main__":
    main()