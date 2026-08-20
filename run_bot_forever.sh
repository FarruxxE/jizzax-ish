#!/bin/bash
cd "$(dirname "$0")"
export TELEGRAM_BOT_TOKEN="8657317286:AAGKYiQPin_mVRE81hL5LSY0OUdP59_jBO8"

while true; do
  echo "$(date) — starting bot" >> /tmp/jizzaxish_bot.log
  venv/bin/python manage.py run_bot
  echo "$(date) — bot process exited, restarting in 5s..." >> /tmp/jizzaxish_bot.log
  sleep 5
done
