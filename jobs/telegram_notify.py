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


def _phone_digits(phone):
    digits = ''.join(ch for ch in (phone or '') if ch.isdigit())
    return digits[-9:] if len(digits) >= 9 else digits


def notify_matching_seekers(vacancy):
    """Ping job seekers whose posted resume is in the same category as this
    new vacancy and whose phone matches a bot subscriber, so they hear about
    it even if they don't check the site every day."""
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        return

    from .models import JobSeeker, TelegramSubscriber

    seeker_phones = {
        _phone_digits(p) for p in
        JobSeeker.objects.filter(category=vacancy.category).values_list('phone', flat=True)
    }
    seeker_phones.discard('')
    if not seeker_phones:
        return

    chat_ids = set()
    for sub in TelegramSubscriber.objects.exclude(phone=''):
        if _phone_digits(sub.phone) in seeker_phones:
            chat_ids.add(sub.chat_id)
    if not chat_ids:
        return

    text = (
        f"🎯 <b>Sizning sohangizda yangi ish o'rni!</b>\n\n"
        f"<b>{html.escape(vacancy.title)}</b>\n"
        f"🏢 {html.escape(vacancy.company_name)}\n"
        f"💰 {html.escape(vacancy.salary_display)}\n"
        f"📍 {html.escape(vacancy.address)}\n\n"
        f"{settings.SITE_URL}{vacancy.get_absolute_url()}"
    )
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    for chat_id in chat_ids:
        try:
            requests.post(url, data={'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}, timeout=5)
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
