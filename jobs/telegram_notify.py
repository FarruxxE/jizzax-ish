import html

import requests
from django.conf import settings


def notify_new_vacancy(vacancy):
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        return

    from .models import TelegramSubscriber

    text = (
        f"🆕 <b>Yangi ish o'rni!</b>\n\n"
        f"<b>{html.escape(vacancy.title)}</b>\n"
        f"🏢 {html.escape(vacancy.company_name)}\n"
        f"💰 {html.escape(vacancy.salary_display)}\n"
        f"📍 {html.escape(vacancy.address)}\n\n"
        f"{settings.SITE_URL}{vacancy.get_absolute_url()}"
    )
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    for sub in TelegramSubscriber.objects.all():
        try:
            requests.post(url, data={'chat_id': sub.chat_id, 'text': text, 'parse_mode': 'HTML'}, timeout=5)
        except Exception:
            pass


def send_login_code(chat_id, code):
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        return False
    text = (
        f"🔐 <b>JIZZAX ISH — kirish kodi</b>\n\n"
        f"Sizning kodingiz: <b>{code}</b>\n\n"
        f"Kodni hech kimga bermang. 5 daqiqa amal qiladi."
    )
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    try:
        r = requests.post(url, data={'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}, timeout=5)
        return r.status_code == 200
    except Exception:
        return False
