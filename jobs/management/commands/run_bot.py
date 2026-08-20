import asyncio
import html
import logging

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, ContextTypes,
    ConversationHandler, MessageHandler, filters,
)

from jobs.models import Category, JobSeeker, TelegramSubscriber, Vacancy

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NAME, CATEGORY, POSITION, PHONE = range(4)


async def safe_answer(query):
    try:
        await query.answer()
    except Exception:
        logger.warning('callback query answer() failed (likely a transient timeout), continuing anyway')


async def safe_edit(query, *args, **kwargs):
    for attempt in range(2):
        try:
            await query.edit_message_text(*args, **kwargs)
            return
        except Exception as e:
            if 'Message is not modified' in str(e):
                return
            logger.warning('edit_message_text failed (attempt %s): %s', attempt + 1, e)


def _site_link_button(text):
    if settings.SITE_URL.startswith('https://'):
        return [InlineKeyboardButton(text, url=settings.SITE_URL)]
    return []


def main_menu_kb():
    rows = [
        [InlineKeyboardButton("🔍 Ish o'rinlarini ko'rish", callback_data='browse')],
        [InlineKeyboardButton("📝 Rezyume joylash", callback_data='resume_start')],
    ]
    site_btn = _site_link_button("🌐 Saytga o'tish")
    if site_btn:
        rows.append(site_btn)
    return InlineKeyboardMarkup(rows)


@sync_to_async
def _get_or_create_subscriber(chat_id, username):
    sub, _ = TelegramSubscriber.objects.get_or_create(chat_id=chat_id, defaults={'username': username or ''})
    return bool(sub.phone)


@sync_to_async
def _save_subscriber_phone(chat_id, phone):
    TelegramSubscriber.objects.filter(chat_id=chat_id).update(phone=phone)


@sync_to_async
def _categories():
    return list(Category.objects.all())


@sync_to_async
def _vacancies_for_category(category_id, limit=8):
    return list(Vacancy.objects.filter(category_id=category_id, status=Vacancy.STATUS_ACTIVE)[:limit])


@sync_to_async
def _vacancy_by_id(vacancy_id):
    return Vacancy.objects.filter(pk=vacancy_id).select_related('category').first()


@sync_to_async
def _search_vacancies(query, limit=8):
    return list(Vacancy.objects.filter(
        Q(title__icontains=query) | Q(company_name__icontains=query) | Q(category__name__icontains=query),
        status=Vacancy.STATUS_ACTIVE,
    ).select_related('category')[:limit])


@sync_to_async
def _create_seeker(full_name, category_id, desired_position, phone):
    category = Category.objects.get(pk=category_id)
    return JobSeeker.objects.create(
        full_name=full_name, category=category, desired_position=desired_position, phone=phone,
    )


WELCOME_TEXT = (
    "👋 Assalomu alaykum! <b>JIZZAX ISH</b> botiga xush kelibsiz.\n\n"
    "Bu yerda Jizzax shahridagi ish topish va ish joylashtirish endi juda oson:\n\n"
    "🔍 <b>Ish o'rinlarini ko'rish</b> — 12 yo'nalish bo'yicha (qurilish, savdo, ta'lim, tibbiyot, IT va h.k.)\n"
    "🔎 <b>Tez qidiruv</b> — /qidir &lt;so'z&gt; buyrug'i bilan\n"
    "💰 <b>Aniq maosh</b> — oylik, kunlik yoki soatlik ko'rsatiladi\n"
    "🕘 <b>Ish jadvali</b> — vaqti va haftalik kunlar soni\n"
    "📞 <b>To'g'ridan-to'g'ri aloqa</b> — kompaniya raqami darhol ko'rinadi\n"
    "📝 <b>Rezyume joylash</b> — bir necha savolga javob bering, tamom\n"
    "🔔 <b>Bildirishnoma</b> — yangi vakansiya chiqqanda birinchi bo'lib bilib olasiz\n\n"
    "Quyidagi tugmalardan birini tanlang 👇"
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    has_phone = await _get_or_create_subscriber(update.effective_chat.id, user.username if user else '')
    await update.message.reply_text(WELCOME_TEXT, parse_mode='HTML', reply_markup=main_menu_kb())

    if not has_phone:
        contact_kb = ReplyKeyboardMarkup(
            [[KeyboardButton("📱 Telefon raqamni ulash", request_contact=True)]],
            resize_keyboard=True, one_time_keyboard=True,
        )
        await update.message.reply_text(
            "Saytga kod bilan tez kirish uchun telefon raqamingizni ulang:",
            reply_markup=contact_kb,
        )


async def contact_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    if not contact or contact.user_id != update.effective_user.id:
        await update.message.reply_text("Iltimos, faqat o'zingizning raqamingizni ulang.", reply_markup=ReplyKeyboardRemove())
        return
    phone = contact.phone_number
    if not phone.startswith('+'):
        phone = '+' + phone
    await _save_subscriber_phone(update.effective_chat.id, phone)
    await update.message.reply_text(
        f"✅ Raqamingiz ulandi: {phone}\nEndi saytda \"Kod bilan kirish\" orqali tez kira olasiz.",
        reply_markup=ReplyKeyboardRemove(),
    )


ADMIN_PHONE = '+998904933303'

HELP_TEXT = WELCOME_TEXT + (
    "\n\n👤 <b>Admin bilan bog'lanish</b>\n"
    "Qandaydir muammo yoki taklif bo'lsa, shu nomer bilan bog'laning:\n"
    "📱 Telegram: @farrux_erkinovvv\n"
    f"📞 Telefon: {ADMIN_PHONE}"
)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode='HTML', reply_markup=main_menu_kb())


async def show_categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    categories = await _categories()
    buttons = []
    row = []
    for i, cat in enumerate(categories):
        row.append(InlineKeyboardButton(f'{cat.icon} {cat.name}', callback_data=f'cat:{cat.id}'))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton('⬅️ Orqaga', callback_data='menu')])
    await safe_edit(query, "Kerakli yo'nalishni tanlang:", reply_markup=InlineKeyboardMarkup(buttons))


async def show_vacancies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    category_id = int(query.data.split(':')[1])
    vacancies = await _vacancies_for_category(category_id)

    if not vacancies:
        await safe_edit(query, 
            "Hozircha bu yo'nalishda ochiq ish o'rni yo'q.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('⬅️ Orqaga', callback_data='browse')]]),
        )
        return

    buttons = [[InlineKeyboardButton(f'{v.title} — {v.company_name}', callback_data=f'vac:{v.id}')] for v in vacancies]
    buttons.append([InlineKeyboardButton('⬅️ Orqaga', callback_data='browse')])
    await safe_edit(query, "Mos ish o'rinlari:", reply_markup=InlineKeyboardMarkup(buttons))


async def show_vacancy_detail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    vacancy_id = int(query.data.split(':')[1])
    v = await _vacancy_by_id(vacancy_id)
    if not v:
        await safe_edit(query, "Bu ish o'rni topilmadi.")
        return

    text = (
        f"<b>{html.escape(v.title)}</b>\n"
        f"🏢 {html.escape(v.company_name)}\n"
        f"💰 {html.escape(v.salary_display)}\n"
        f"🕘 {html.escape(v.schedule_display)}\n"
        f"📍 {html.escape(v.address)}\n"
        f"📞 {html.escape(v.phone)}\n\n"
        f"{html.escape(v.description)}"
    )
    rows = []
    site_btn = _site_link_button('🌐 Saytda ochish')
    if site_btn:
        rows.append([InlineKeyboardButton('🌐 Saytda ochish', url=f'{settings.SITE_URL}{v.get_absolute_url()}')])
    rows.append([InlineKeyboardButton('⬅️ Orqaga', callback_data=f'cat:{v.category_id}')])
    buttons = InlineKeyboardMarkup(rows)
    await safe_edit(query, text, parse_mode='HTML', reply_markup=buttons)


async def back_to_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    await safe_edit(query, "Bosh menyu:", reply_markup=main_menu_kb())


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Qidirish uchun: /qidir <kalit so'z>\nMasalan: /qidir sotuvchi")
        return
    q = ' '.join(context.args)
    results = await _search_vacancies(q)
    if not results:
        await update.message.reply_text(f'"{q}" bo\'yicha hech narsa topilmadi.')
        return
    buttons = [[InlineKeyboardButton(f'{v.title} — {v.company_name}', callback_data=f'vac:{v.id}')] for v in results]
    await update.message.reply_text(f'"{q}" bo\'yicha topildi:', reply_markup=InlineKeyboardMarkup(buttons))


# --- Resume posting conversation ---

async def resume_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    await safe_edit(query, "Ismingiz va familiyangizni yozing:")
    return NAME


async def resume_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['full_name'] = update.message.text.strip()
    categories = await _categories()
    buttons = [[InlineKeyboardButton(f'{c.icon} {c.name}', callback_data=f'rescat:{c.id}')] for c in categories]
    await update.message.reply_text("Qaysi yo'nalishda ish qidiryapsiz?", reply_markup=InlineKeyboardMarkup(buttons))
    return CATEGORY


async def resume_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    context.user_data['category_id'] = int(query.data.split(':')[1])
    await safe_edit(query, "Qaysi lavozimda ishlamoqchisiz? (masalan: Sotuvchi)")
    return POSITION


async def resume_position(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['desired_position'] = update.message.text.strip()
    await update.message.reply_text("Telefon raqamingizni yuboring (masalan: +998901234567):")
    return PHONE


async def resume_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.text.strip()
    data = context.user_data
    await _create_seeker(data['full_name'], data['category_id'], data['desired_position'], phone)
    await update.message.reply_text(
        "✅ Rezyumeingiz muvaffaqiyatli joylandi! Ish beruvchilar sizga bog'lanishi mumkin.",
        reply_markup=main_menu_kb(),
    )
    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Bekor qilindi.", reply_markup=main_menu_kb())
    return ConversationHandler.END


async def restart_from_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Fallback used when a user is stuck in a stale conversation state
    (e.g. after a bot restart) and either sends /start or re-clicks
    'Rezyume joylash'. Cleanly resets them instead of silently ignoring."""
    context.user_data.clear()
    if update.callback_query:
        return await resume_start(update, context)
    await start(update, context)
    return ConversationHandler.END


async def error_handler(update, context: ContextTypes.DEFAULT_TYPE):
    logger.error('Unhandled exception while processing update %s', update, exc_info=context.error)


class Command(BaseCommand):
    help = 'Run the JIZZAX ISH Telegram bot (long polling).'

    def handle(self, *args, **options):
        token = settings.TELEGRAM_BOT_TOKEN
        if not token:
            self.stderr.write(self.style.ERROR('TELEGRAM_BOT_TOKEN environment variable is not set.'))
            return

        asyncio.set_event_loop(asyncio.new_event_loop())

        app = Application.builder().token(token).build()

        resume_conv = ConversationHandler(
            entry_points=[CallbackQueryHandler(resume_start, pattern='^resume_start$')],
            states={
                NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, resume_name)],
                CATEGORY: [CallbackQueryHandler(resume_category, pattern=r'^rescat:\d+$')],
                POSITION: [MessageHandler(filters.TEXT & ~filters.COMMAND, resume_position)],
                PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, resume_phone)],
            },
            fallbacks=[
                CommandHandler('cancel', cancel),
                CommandHandler('start', restart_from_conversation),
                CallbackQueryHandler(restart_from_conversation, pattern='^resume_start$'),
            ],
        )

        app.add_handler(CommandHandler('start', start))
        app.add_handler(CommandHandler('help', help_command))
        app.add_handler(MessageHandler(filters.CONTACT, contact_handler))
        app.add_handler(CommandHandler('qidir', search_command))
        app.add_handler(resume_conv)
        app.add_handler(CallbackQueryHandler(show_categories, pattern='^browse$'))
        app.add_handler(CallbackQueryHandler(back_to_menu, pattern='^menu$'))
        app.add_handler(CallbackQueryHandler(show_vacancies, pattern=r'^cat:\d+$'))
        app.add_handler(CallbackQueryHandler(show_vacancy_detail, pattern=r'^vac:\d+$'))
        app.add_error_handler(error_handler)

        self.stdout.write(self.style.SUCCESS('JIZZAX ISH bot started (long polling)...'))

        while True:
            try:
                app.run_polling(drop_pending_updates=True, close_loop=False)
                break
            except Exception:
                logger.exception('run_polling crashed — restarting in 5 seconds')
                import time
                time.sleep(5)
                asyncio.set_event_loop(asyncio.new_event_loop())
