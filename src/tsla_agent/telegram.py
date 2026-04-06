from __future__ import annotations

import requests


def _discover_chat_id(bot_token: str) -> str:
    response = requests.get(
        f"https://api.telegram.org/bot{bot_token}/getUpdates",
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()

    for update in reversed(payload.get("result", [])):
        message = update.get("message") or update.get("edited_message") or update.get("channel_post") or update.get("edited_channel_post")
        if message and isinstance(message, dict):
            chat = message.get("chat", {})
            chat_id = chat.get("id")
            if chat_id is not None:
                return str(chat_id)

        callback_query = update.get("callback_query", {})
        callback_message = callback_query.get("message", {}) if isinstance(callback_query, dict) else {}
        chat = callback_message.get("chat", {}) if isinstance(callback_message, dict) else {}
        chat_id = chat.get("id")
        if chat_id is not None:
            return str(chat_id)

    raise ValueError(
        "Telegram chat ID is not configured and no recent chat was found. Open the bot in Telegram and send /start first."
    )


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> None:
    if not bot_token:
        raise ValueError("Telegram bot token is required.")

    resolved_chat_id = chat_id.strip() or _discover_chat_id(bot_token)

    response = requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json={
            "chat_id": resolved_chat_id,
            "text": text,
            "disable_web_page_preview": True,
        },
        timeout=30,
    )
    response.raise_for_status()
