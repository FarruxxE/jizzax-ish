#!/bin/bash
cd "$(dirname "$0")"
export TELEGRAM_BOT_TOKEN="8657317286:AAGKYiQPin_mVRE81hL5LSY0OUdP59_jBO8"
export SITE_URL="http://localhost:8020"

while true; do
  echo "$(date) — starting server" >> /tmp/jizzaxish_server.log
  venv/bin/python manage.py runserver 0.0.0.0:8020
  echo "$(date) — server exited, restarting in 5s..." >> /tmp/jizzaxish_server.log
  sleep 5
done
