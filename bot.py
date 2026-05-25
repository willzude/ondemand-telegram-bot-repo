"""
Telegram bot that forwards messages to an OnDemand agent.

Run with: python bot.py
"""

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ondemand_client import OnDemandClient

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
# python-telegram-bot's httpx logger is very chatty - quiet it down.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID_RAW = os.getenv("TELEGRAM_ALLOWED_USER_ID", "").strip()
ALLOWED_USER_ID: Optional[int] = (
    int(ALLOWED_USER_ID_RAW) if ALLOWED_USER_ID_RAW.isdigit() else None
)

ONDEMAND_API_KEY = os.getenv("ONDEMAND_API_KEY")
ONDEMAND_EXTERNAL_USER_ID = os.getenv("ONDEMAND_EXTERNAL_USER_ID", "").strip() or None
ONDEMAND_AGENT_IDS = [
    a.strip() for a in os.getenv("ONDEMAND_AGENT_IDS", "").split(",") if a.strip()
]
ONDEMAND_ENDPOINT_ID = os.getenv("ONDEMAND_ENDPOINT_ID", "predefined-claude-4-7-opus")
ONDEMAND_FULFILLMENT_PROMPT = os.getenv("ONDEMAND_FULFILLMENT_PROMPT", "")
ONDEMAND_TEMPERATURE = float(os.getenv("ONDEMAND_TEMPERATURE", "0.7"))
ONDEMAND_TOP_P = float(os.getenv("ONDEMAND_TOP_P", "1.0"))

# Deployment mode:
#   - If WEBHOOK_URL is set, run as a webhook server (production / OnDemand Serverless).
#   - If not, run with long polling (local development).
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
PORT = int(os.getenv("PORT", "8080"))

# Telegram caps a single message at 4096 chars.
TELEGRAM_MAX_MESSAGE_LENGTH = 4000  # leave a little headroom


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def is_authorised(update: Update) -> bool:
    """Check whether the incoming message is from the allowed user."""
    if ALLOWED_USER_ID is None:
        return True  # no whitelist configured = open
    user = update.effective_user
    return user is not None and user.id == ALLOWED_USER_ID


def split_for_telegram(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split a long reply into Telegram-sized chunks, preferring paragraph breaks."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        # Try to break at the last double-newline before the limit.
        split_at = remaining.rfind("\n\n", 0, limit)
        if split_at == -1:
            split_at = remaining.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorised(update):
        logger.warning("Unauthorised /start from user_id=%s", update.effective_user.id)
        await update.message.reply_text("Sorry, this bot is private.")
        return

    await update.message.reply_text(
        "Hi! I'm your personal assistant. I can search the web, read your "
        "inbox, and help with day-to-day tasks.\n\n"
        "Just send me a message to get started.\n\n"
        "Commands:\n"
        "/reset — clear our conversation history\n"
        "/help — show this message again"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorised(update):
        return
    await update.message.reply_text(
        "Send me any message and I'll forward it to the OnDemand agent.\n\n"
        "Commands:\n"
        "/reset — clear our conversation history\n"
        "/help — show this message"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorised(update):
        return
    client: OnDemandClient = context.application.bot_data["ondemand"]
    try:
        client.reset_session()
        await update.message.reply_text("Memory cleared. Starting fresh.")
    except Exception:
        logger.exception("Failed to reset OnDemand session")
        await update.message.reply_text("Couldn't reset the session. Try again?")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorised(update):
        logger.warning(
            "Unauthorised message from user_id=%s", update.effective_user.id
        )
        await update.message.reply_text("Sorry, this bot is private.")
        return

    user_text = update.message.text
    if not user_text:
        return

    client: OnDemandClient = context.application.bot_data["ondemand"]

    # Show "typing..." in Telegram while the agent thinks.
    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action=ChatAction.TYPING
    )

    try:
        answer = client.ask(user_text)
    except Exception:
        logger.exception("OnDemand query failed")
        await update.message.reply_text(
            "Something went wrong talking to the agent. Try again in a moment."
        )
        return

    for chunk in split_for_telegram(answer):
        await update.message.reply_text(chunk)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled error in handler", exc_info=context.error)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    missing = []
    if not TELEGRAM_BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not ONDEMAND_API_KEY:
        missing.append("ONDEMAND_API_KEY")
    if not ONDEMAND_AGENT_IDS:
        missing.append("ONDEMAND_AGENT_IDS")
    if missing:
        raise SystemExit(
            f"Missing required env vars: {', '.join(missing)}. "
            f"Copy .env.example to .env and fill it in."
        )

    ondemand = OnDemandClient(
        api_key=ONDEMAND_API_KEY,
        agent_ids=ONDEMAND_AGENT_IDS,
        endpoint_id=ONDEMAND_ENDPOINT_ID,
        fulfillment_prompt=ONDEMAND_FULFILLMENT_PROMPT,
        external_user_id=ONDEMAND_EXTERNAL_USER_ID,
        temperature=ONDEMAND_TEMPERATURE,
        top_p=ONDEMAND_TOP_P,
    )

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.bot_data["ondemand"] = ondemand

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(on_error)

    if ALLOWED_USER_ID:
        logger.info("Bot is locked to user_id=%s", ALLOWED_USER_ID)
    else:
        logger.warning("No TELEGRAM_ALLOWED_USER_ID set — bot is OPEN to anyone")

    # ============================================================
    # VERSION MARKER: webhook-fix-v2
    # If you see this line in the logs, the new code is deployed.
    # ============================================================
    logger.info("==== VERSION CHECK: webhook-fix-v2 ====")

    # Diagnostic: log the webhook config state to make troubleshooting easier.
    logger.info("WEBHOOK_URL env var raw value: %r", os.getenv("WEBHOOK_URL"))
    logger.info("WEBHOOK_URL after strip: %r", WEBHOOK_URL)
    logger.info("PORT env var: %s", PORT)

    if WEBHOOK_URL:
        # Webhook mode — used in production (e.g. OnDemand Serverless).
        # Telegram pushes updates to <WEBHOOK_URL>/<TELEGRAM_BOT_TOKEN>.
        webhook_path = TELEGRAM_BOT_TOKEN
        full_webhook_url = f"{WEBHOOK_URL.rstrip('/')}/{webhook_path}"
        logger.info("Starting bot in WEBHOOK mode on port %s", PORT)
        logger.info("Webhook URL: %s", full_webhook_url)
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT,
            url_path=webhook_path,
            webhook_url=full_webhook_url,
            allowed_updates=Update.ALL_TYPES,
        )
    else:
        # Polling mode — used for local development.
        logger.info("Starting bot in POLLING mode. Press Ctrl-C to stop.")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()