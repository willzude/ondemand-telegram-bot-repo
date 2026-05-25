"""
One-off helper to register your bot's webhook URL with Telegram.

Run this AFTER deploying to OnDemand Serverless and getting your public URL.

Usage:
    1. Make sure .env has TELEGRAM_BOT_TOKEN and WEBHOOK_URL set
       (WEBHOOK_URL = the public URL OnDemand gave you after deployment).
    2. Run: python set_webhook.py

Run it again any time the public URL changes (e.g. you redeploy and the
URL is different).
"""

import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()


def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        sys.exit("TELEGRAM_BOT_TOKEN not set in .env")
    if not WEBHOOK_URL:
        sys.exit("WEBHOOK_URL not set in .env")

    full_url = f"{WEBHOOK_URL.rstrip('/')}/{TELEGRAM_BOT_TOKEN}"
    api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setWebhook"

    print(f"Registering webhook: {full_url}")
    response = requests.post(api_url, json={"url": full_url}, timeout=15)
    data = response.json()

    if response.status_code == 200 and data.get("ok"):
        print("✅ Webhook registered.")
        print(f"   Description: {data.get('description')}")
    else:
        print(f"❌ Failed: {response.status_code}")
        print(data)
        sys.exit(1)

    # Show current webhook info for confirmation.
    info_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getWebhookInfo"
    info = requests.get(info_url, timeout=15).json()
    print("\nCurrent webhook info:")
    for k, v in info.get("result", {}).items():
        print(f"   {k}: {v}")


if __name__ == "__main__":
    main()