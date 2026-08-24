#!/bin/bash
cd "$(dirname "$0")"

while true; do
  echo "$(date) — starting tailwind watcher" >> /tmp/jizzaxish_tailwind.log
  ./tailwindcss-cli -i tailwind_src/input.css -o static/css/tailwind.css --watch=always < /dev/null
  echo "$(date) — tailwind watcher exited, restarting in 5s..." >> /tmp/jizzaxish_tailwind.log
  sleep 5
done
