from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Q, Value, When
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

import stripe

from .models import Category, Vacancy, JobSeeker, TelegramSubscriber, LoginCode
from .telegram_notify import notify_new_vacancy, notify_matching_seekers, send_login_code

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff)

PAYMENT_ADMIN_TELEGRAM = '@farrux_erkinovvv'

TIER_DURATION_DAYS = {
    Vacancy.TIER_TOP: 3,
    Vacancy.TIER_VIP: 5,
}


def tier_expiry(tier):
    days = TIER_DURATION_DAYS.get(tier)
    return timezone.now() + timezone.timedelta(days=days) if days else None


DAILY_POST_LIMIT = 3


def daily_post_count(user, model):
    since = timezone.now() - timezone.timedelta(hours=24)
    return model.objects.filter(posted_by=user, created_at__gte=since).count()


def resolve_category(category_id, custom_name):
    """Handles the 'Boshqa (o'zim yozaman)' option — get_or_create a Category
    from the free-typed name instead of picking from the fixed list."""
    if category_id == 'boshqa':
        custom_name = (custom_name or '').strip()
        if not custom_name:
            return None
        category, _ = Category.objects.get_or_create(
            slug=slugify(custom_name),
            defaults={'name': custom_name, 'icon': '💼', 'order': 99},
        )
        return category
    return Category.objects.filter(pk=category_id).first()


def rank_by_tier(queryset):
    """Order a Vacancy queryset: unexpired VIP first, then unexpired TOP, then
    everything else, newest first within each tier — closed listings sink to the bottom."""
    now = timezone.now()
    return queryset.annotate(
        _tier_rank=Case(
            When(status=Vacancy.STATUS_CLOSED, then=Value(9)),
            When(tier=Vacancy.TIER_VIP, tier_expires_at__gt=now, then=Value(0)),
            When(tier=Vacancy.TIER_TOP, tier_expires_at__gt=now, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    ).order_by('_tier_rank', '-created_at')


def rank_seekers_by_tier(queryset):
    """Same idea as rank_by_tier but for JobSeeker, which has no status field."""
    now = timezone.now()
    return queryset.annotate(
        _tier_rank=Case(
            When(tier=Vacancy.TIER_VIP, tier_expires_at__gt=now, then=Value(0)),
            When(tier=Vacancy.TIER_TOP, tier_expires_at__gt=now, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    ).order_by('_tier_rank', '-created_at')


def home(request):
    categories = Category.objects.all()
    featured = Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE, is_featured=True)[:8]
    latest = rank_by_tier(Vacancy.objects.all())[:8]
    daily_jobs = rank_by_tier(Vacancy.objects.filter(salary_type=Vacancy.SALARY_DAILY))[:6]
    seekers = rank_seekers_by_tier(JobSeeker.objects.all())[:4]
    stats = {
        'vacancies_count': Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE).count(),
        'companies_count': Vacancy.objects.values('company_name').distinct().count(),
        'categories_count': Category.objects.count(),
        'seekers_count': JobSeeker.objects.count(),
    }
    return render(request, 'jobs/home.html', {
        'categories': categories,
        'featured': featured,
        'latest': latest,
        'daily_jobs': daily_jobs,
        'seekers': seekers,
        'stats': stats,
    })


def vacancy_list(request):
    vacancies = rank_by_tier(Vacancy.objects.select_related('category'))

    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '')
    work_type = request.GET.get('work_type', '')
    salary_type = request.GET.get('salary_type', '')

    if q:
        vacancies = vacancies.filter(
            Q(title__icontains=q) | Q(company_name__icontains=q) | Q(description__icontains=q)
            | Q(requirements__icontains=q) | Q(category__name__icontains=q) | Q(address__icontains=q)
        )
    if category:
        vacancies = vacancies.filter(category__slug=category)
    if work_type:
        vacancies = vacancies.filter(work_type=work_type)
    if salary_type:
        vacancies = vacancies.filter(salary_type=salary_type)

    total_count = vacancies.count()
    paginator = Paginator(vacancies, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'jobs/vacancy_list.html', {
        'vacancies': page_obj,
        'total_count': total_count,
        'categories': Category.objects.all(),
        'work_type_choices': Vacancy.WORK_TYPE_CHOICES,
        'salary_type_choices': Vacancy.SALARY_CHOICES,
        'query': q,
        'selected_category': category,
        'selected_work_type': work_type,
        'selected_salary_type': salary_type,
    })


def vacancy_detail(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug)
    Vacancy.objects.filter(pk=vacancy.pk).update(views_count=vacancy.views_count + 1)
    vacancy.views_count += 1
    similar = Vacancy.objects.filter(category=vacancy.category, status=Vacancy.STATUS_ACTIVE).exclude(pk=vacancy.pk)[:4]
    return render(request, 'jobs/vacancy_detail.html', {
        'vacancy': vacancy,
        'similar': similar,
    })


@login_required
def post_job(request):
    categories = Category.objects.all()
    default_salary_type = Vacancy.SALARY_DAILY if request.GET.get('turi') == 'kunlik' else Vacancy.SALARY_MONTHLY
    posts_today = daily_post_count(request.user, Vacancy)
    limit_reached = posts_today >= DAILY_POST_LIMIT

    if request.method == 'POST':
        if limit_reached:
            messages.error(request, f"Kuniga faqat {DAILY_POST_LIMIT} ta e'lon joylash mumkin. Ertaga qayta urinib ko'ring.")
            return render(request, 'jobs/post_job.html', {
                'categories': categories, 'default_salary_type': default_salary_type,
                'limit_reached': limit_reached, 'posts_today': posts_today, 'daily_limit': DAILY_POST_LIMIT,
            })
        title = request.POST.get('title', '').strip()
        company_name = request.POST.get('company_name', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        requirements = request.POST.get('requirements', '').strip()
        benefits = request.POST.get('benefits', '').strip()
        salary_type = request.POST.get('salary_type', Vacancy.SALARY_MONTHLY)
        salary_min = request.POST.get('salary_min') or None
        salary_max = request.POST.get('salary_max') or None
        work_type = request.POST.get('work_type', Vacancy.WORK_FULL_TIME)
        work_start = request.POST.get('work_start') or None
        work_end = request.POST.get('work_end') or None
        days_per_week = request.POST.get('days_per_week') or 6
        positions_count = request.POST.get('positions_count') or 1
        age_min = request.POST.get('age_min') or None
        age_max = request.POST.get('age_max') or None
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        telegram = request.POST.get('telegram', '').strip()
        tier_choice = request.POST.get('tier', Vacancy.TIER_FREE)
        if tier_choice not in (Vacancy.TIER_FREE, Vacancy.TIER_TOP, Vacancy.TIER_VIP):
            tier_choice = Vacancy.TIER_FREE

        category = resolve_category(category_id, request.POST.get('custom_category')) if category_id else None

        if title and company_name and category and description and address and phone:
            base_slug = slugify(f'{title}-{company_name}') or 'vakansiya'
            slug = base_slug
            n = 1
            while Vacancy.objects.filter(slug=slug).exists():
                n += 1
                slug = f'{base_slug}-{n}'

            vacancy = Vacancy.objects.create(
                title=title, slug=slug, category=category, company_name=company_name,
                description=description, requirements=requirements, benefits=benefits,
                salary_type=salary_type, salary_min=salary_min, salary_max=salary_max,
                work_type=work_type, work_start=work_start, work_end=work_end,
                days_per_week=days_per_week, positions_count=positions_count,
                age_min=age_min, age_max=age_max,
                address=address, phone=phone, telegram=telegram,
                posted_by=request.user,
                requested_tier=tier_choice if tier_choice != Vacancy.TIER_FREE else None,
            )
            try:
                send_mail(
                    subject=f'Yangi vakansiya: {title}',
                    message=f'{title} — {company_name}\nTelefon: {phone}',
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[settings.DEFAULT_FROM_EMAIL],
                    fail_silently=True,
                )
            except Exception:
                pass
            try:
                notify_new_vacancy(vacancy)
            except Exception:
                pass
            try:
                notify_matching_seekers(vacancy)
            except Exception:
                pass

            if tier_choice == Vacancy.TIER_FREE:
                messages.success(request, "Ish o'rningiz muvaffaqiyatli joylandi!")
                return redirect('jobs:home')
            return redirect('jobs:payment_pending', slug=vacancy.slug)
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/post_job.html', {
        'categories': categories, 'default_salary_type': default_salary_type,
        'limit_reached': limit_reached, 'posts_today': posts_today, 'daily_limit': DAILY_POST_LIMIT,
    })


@login_required
def edit_job(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    categories = Category.objects.all()

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        company_name = request.POST.get('company_name', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        requirements = request.POST.get('requirements', '').strip()
        benefits = request.POST.get('benefits', '').strip()
        salary_type = request.POST.get('salary_type', Vacancy.SALARY_MONTHLY)
        salary_min = request.POST.get('salary_min') or None
        salary_max = request.POST.get('salary_max') or None
        work_type = request.POST.get('work_type', Vacancy.WORK_FULL_TIME)
        work_start = request.POST.get('work_start') or None
        work_end = request.POST.get('work_end') or None
        days_per_week = request.POST.get('days_per_week') or 6
        positions_count = request.POST.get('positions_count') or 1
        age_min = request.POST.get('age_min') or None
        age_max = request.POST.get('age_max') or None
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        telegram = request.POST.get('telegram', '').strip()

        category = resolve_category(category_id, request.POST.get('custom_category')) if category_id else None

        if title and company_name and category and description and address and phone:
            vacancy.title = title
            vacancy.company_name = company_name
            vacancy.category = category
            vacancy.description = description
            vacancy.requirements = requirements
            vacancy.benefits = benefits
            vacancy.salary_type = salary_type
            vacancy.salary_min = salary_min
            vacancy.salary_max = salary_max
            vacancy.work_type = work_type
            vacancy.work_start = work_start
            vacancy.work_end = work_end
            vacancy.days_per_week = days_per_week
            vacancy.positions_count = positions_count
            vacancy.age_min = age_min
            vacancy.age_max = age_max
            vacancy.address = address
            vacancy.phone = phone
            vacancy.telegram = telegram
            vacancy.save()
            messages.success(request, "E'lon muvaffaqiyatli yangilandi!")
            return redirect(vacancy.get_absolute_url())
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/edit_job.html', {'vacancy': vacancy, 'categories': categories})


@login_required
def payment_pending(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if not vacancy.requested_tier:
        return redirect('jobs:home')
    price = Vacancy.TIER_PRICES.get(vacancy.requested_tier, 0)
    return render(request, 'jobs/payment_pending.html', {
        'vacancy': vacancy,
        'price': price,
        'admin_telegram': PAYMENT_ADMIN_TELEGRAM,
        'stripe_enabled': bool(settings.STRIPE_SECRET_KEY),
    })


@login_required
def confirm_payment_demo(request, slug):
    """Temporary self-service demo confirm — stands in for real Payme/Click
    processing until a payment gateway is wired up. Owner-only."""
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if request.method == 'POST' and vacancy.requested_tier:
        vacancy.tier = vacancy.requested_tier
        vacancy.tier_expires_at = tier_expiry(vacancy.tier)
        vacancy.requested_tier = None
        vacancy.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{vacancy.title}" endi {vacancy.tier} tarifida faol! (demo to\'lov)')
        return redirect(vacancy.get_absolute_url())
    return redirect('jobs:my_postings')


@login_required
def stripe_checkout(request, slug):
    """Create a Stripe test-mode Checkout Session for a VIP/TOP purchase.
    UZS is a 2-decimal currency on Stripe's side, so amounts are sent x100."""
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if not vacancy.requested_tier or not settings.STRIPE_SECRET_KEY:
        return redirect('jobs:payment_pending', slug=slug)

    price = Vacancy.TIER_PRICES.get(vacancy.requested_tier, 0)
    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        session = stripe.checkout.Session.create(
            mode='payment',
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'uzs',
                    'product_data': {'name': f'{vacancy.requested_tier} e\'lon — {vacancy.title}'},
                    'unit_amount': price * 100,
                },
                'quantity': 1,
            }],
            metadata={'vacancy_slug': vacancy.slug},
            success_url=f'{settings.SITE_URL}{reverse("jobs:stripe_success", args=[vacancy.slug])}?session_id={{CHECKOUT_SESSION_ID}}',
            cancel_url=f'{settings.SITE_URL}{reverse("jobs:payment_pending", args=[vacancy.slug])}',
        )
    except stripe.error.InvalidRequestError:
        messages.error(
            request,
            f"Stripe {price:,} so'mlik to'lovni qabul qila olmaydi (minimal chegaradan past). "
            "Iltimos, quyidagi \"To'landim (demo)\" yoki karta o'tkazmasi usulidan foydalaning.".replace(',', ' '),
        )
        return redirect('jobs:payment_pending', slug=slug)
    return redirect(session.url, permanent=False)


@login_required
def stripe_success(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    session_id = request.GET.get('session_id')
    if not session_id or not vacancy.requested_tier or not settings.STRIPE_SECRET_KEY:
        return redirect('jobs:payment_pending', slug=slug)

    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        messages.error(request, "To'lovni tekshirib bo'lmadi. Qaytadan urinib ko'ring.")
        return redirect('jobs:payment_pending', slug=slug)

    if session.payment_status == 'paid' and session.metadata.vacancy_slug == vacancy.slug:
        vacancy.tier = vacancy.requested_tier
        vacancy.tier_expires_at = tier_expiry(vacancy.tier)
        vacancy.requested_tier = None
        vacancy.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'To\'lov muvaffaqiyatli! "{vacancy.title}" endi {vacancy.tier} tarifida faol.')
        return redirect(vacancy.get_absolute_url())

    messages.error(request, "To'lov tasdiqlanmadi.")
    return redirect('jobs:payment_pending', slug=slug)


@login_required
def payment_pending_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    if not seeker.requested_tier:
        return redirect('jobs:home')
    price = Vacancy.TIER_PRICES.get(seeker.requested_tier, 0)
    return render(request, 'jobs/payment_pending_seeker.html', {
        'seeker': seeker,
        'price': price,
        'admin_telegram': PAYMENT_ADMIN_TELEGRAM,
        'stripe_enabled': bool(settings.STRIPE_SECRET_KEY),
    })


@login_required
def confirm_payment_demo_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    if request.method == 'POST' and seeker.requested_tier:
        seeker.tier = seeker.requested_tier
        seeker.tier_expires_at = tier_expiry(seeker.tier)
        seeker.requested_tier = None
        seeker.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{seeker.full_name}" rezyumesi endi {seeker.tier} tarifida faol! (demo to\'lov)')
        return redirect('jobs:seeker_list')
    return redirect('jobs:my_postings')


@login_required
def stripe_checkout_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    if not seeker.requested_tier or not settings.STRIPE_SECRET_KEY:
        return redirect('jobs:payment_pending_seeker', pk=pk)

    price = Vacancy.TIER_PRICES.get(seeker.requested_tier, 0)
    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        session = stripe.checkout.Session.create(
            mode='payment',
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'uzs',
                    'product_data': {'name': f'{seeker.requested_tier} rezyume — {seeker.full_name}'},
                    'unit_amount': price * 100,
                },
                'quantity': 1,
            }],
            metadata={'seeker_pk': str(seeker.pk)},
            success_url=f'{settings.SITE_URL}{reverse("jobs:stripe_success_seeker", args=[seeker.pk])}?session_id={{CHECKOUT_SESSION_ID}}',
            cancel_url=f'{settings.SITE_URL}{reverse("jobs:payment_pending_seeker", args=[seeker.pk])}',
        )
    except stripe.error.InvalidRequestError:
        messages.error(
            request,
            f"Stripe {price:,} so'mlik to'lovni qabul qila olmaydi (minimal chegaradan past). "
            "Iltimos, quyidagi \"To'landim (demo)\" yoki karta o'tkazmasi usulidan foydalaning.".replace(',', ' '),
        )
        return redirect('jobs:payment_pending_seeker', pk=pk)
    return redirect(session.url, permanent=False)


@login_required
def stripe_success_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    session_id = request.GET.get('session_id')
    if not session_id or not seeker.requested_tier or not settings.STRIPE_SECRET_KEY:
        return redirect('jobs:payment_pending_seeker', pk=pk)

    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        messages.error(request, "To'lovni tekshirib bo'lmadi. Qaytadan urinib ko'ring.")
        return redirect('jobs:payment_pending_seeker', pk=pk)

    if session.payment_status == 'paid' and session.metadata.seeker_pk == str(seeker.pk):
        seeker.tier = seeker.requested_tier
        seeker.tier_expires_at = tier_expiry(seeker.tier)
        seeker.requested_tier = None
        seeker.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'To\'lov muvaffaqiyatli! "{seeker.full_name}" rezyumesi endi {seeker.tier} tarifida faol.')
        return redirect('jobs:seeker_list')

    messages.error(request, "To'lov tasdiqlanmadi.")
    return redirect('jobs:payment_pending_seeker', pk=pk)


def seeker_list(request):
    seekers = rank_seekers_by_tier(JobSeeker.objects.select_related('category'))
    category = request.GET.get('category', '')
    if category:
        seekers = seekers.filter(category__slug=category)

    paginator = Paginator(seekers, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'jobs/seeker_list.html', {
        'seekers': page_obj,
        'categories': Category.objects.all(),
        'selected_category': category,
    })


@login_required
def post_resume(request):
    categories = Category.objects.all()
    posts_today = daily_post_count(request.user, JobSeeker)
    limit_reached = posts_today >= DAILY_POST_LIMIT

    if request.method == 'POST':
        if limit_reached:
            messages.error(request, f"Kuniga faqat {DAILY_POST_LIMIT} ta rezyume joylash mumkin. Ertaga qayta urinib ko'ring.")
            return render(request, 'jobs/post_resume.html', {
                'categories': categories, 'limit_reached': limit_reached,
                'posts_today': posts_today, 'daily_limit': DAILY_POST_LIMIT,
            })
        full_name = request.POST.get('full_name', '').strip()
        category_id = request.POST.get('category')
        desired_position = request.POST.get('desired_position', '').strip()
        experience_years = request.POST.get('experience_years') or 0
        expected_salary = request.POST.get('expected_salary') or None
        phone = request.POST.get('phone', '').strip()
        bio = request.POST.get('bio', '').strip()
        tier_choice = request.POST.get('tier', Vacancy.TIER_FREE)
        if tier_choice not in (Vacancy.TIER_FREE, Vacancy.TIER_TOP, Vacancy.TIER_VIP):
            tier_choice = Vacancy.TIER_FREE

        category = resolve_category(category_id, request.POST.get('custom_category')) if category_id else None

        if full_name and category and desired_position and phone:
            seeker = JobSeeker.objects.create(
                full_name=full_name, category=category, desired_position=desired_position,
                experience_years=experience_years, expected_salary=expected_salary,
                phone=phone, bio=bio, posted_by=request.user,
                requested_tier=tier_choice if tier_choice != Vacancy.TIER_FREE else None,
            )
            if tier_choice != Vacancy.TIER_FREE:
                return redirect('jobs:payment_pending_seeker', pk=seeker.pk)
            matches = Vacancy.objects.filter(category=category, status=Vacancy.STATUS_ACTIVE)[:6]
            return render(request, 'jobs/resume_matches.html', {'seeker': seeker, 'matches': matches})
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/post_resume.html', {
        'categories': categories, 'limit_reached': limit_reached,
        'posts_today': posts_today, 'daily_limit': DAILY_POST_LIMIT,
    })


@login_required
def edit_resume(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    categories = Category.objects.all()

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        category_id = request.POST.get('category')
        desired_position = request.POST.get('desired_position', '').strip()
        experience_years = request.POST.get('experience_years') or 0
        expected_salary = request.POST.get('expected_salary') or None
        phone = request.POST.get('phone', '').strip()
        bio = request.POST.get('bio', '').strip()

        category = resolve_category(category_id, request.POST.get('custom_category')) if category_id else None

        if full_name and category and desired_position and phone:
            seeker.full_name = full_name
            seeker.category = category
            seeker.desired_position = desired_position
            seeker.experience_years = experience_years
            seeker.expected_salary = expected_salary
            seeker.phone = phone
            seeker.bio = bio
            seeker.save()
            messages.success(request, "Rezyume muvaffaqiyatli yangilandi!")
            return redirect('jobs:my_postings')
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/edit_resume.html', {'seeker': seeker, 'categories': categories})


def about(request):
    return render(request, 'jobs/about.html')


def contact(request):
    return render(request, 'jobs/contact.html')


def terms(request):
    return render(request, 'jobs/terms.html')


def privacy(request):
    return render(request, 'jobs/privacy.html')


def set_language(request):
    lang = request.GET.get('lang', 'uz')
    next_url = request.META.get('HTTP_REFERER', '/')
    response = redirect(next_url)
    response.set_cookie('lang', lang, max_age=60 * 60 * 24 * 365)
    return response


def register(request):
    if request.user.is_authenticated:
        return redirect('jobs:home')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        phone = request.POST.get('phone', '').strip()
        password = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')

        if not username or not password:
            messages.error(request, "Foydalanuvchi nomi va parolni kiriting.")
        elif password != password2:
            messages.error(request, "Parollar mos kelmadi.")
        elif len(password) < 6:
            messages.error(request, "Parol kamida 6 ta belgidan iborat bo'lishi kerak.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Bu foydalanuvchi nomi band. Boshqasini tanlang.")
        else:
            user = User.objects.create_user(username=username, password=password, first_name=phone)
            auth_login(request, user)
            messages.success(request, f"Xush kelibsiz, {username}!")
            return redirect('jobs:home')

    return render(request, 'jobs/register.html')


def login_view(request):
    if request.user.is_authenticated:
        return redirect('jobs:home')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            auth_login(request, user)
            next_url = request.POST.get('next') or 'jobs:home'
            return redirect(next_url)
        messages.error(request, "Foydalanuvchi nomi yoki parol noto'g'ri.")

    return render(request, 'jobs/login.html', {'next': request.GET.get('next', '')})


def logout_view(request):
    auth_logout(request)
    return redirect('jobs:home')


@login_required
def my_postings(request):
    vacancies = Vacancy.objects.filter(posted_by=request.user).select_related('category')
    seekers = JobSeeker.objects.filter(posted_by=request.user).select_related('category')
    return render(request, 'jobs/my_postings.html', {
        'vacancies': vacancies,
        'seekers': seekers,
    })


@login_required
def toggle_vacancy(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if request.method == 'POST':
        vacancy.status = Vacancy.STATUS_CLOSED if vacancy.status == Vacancy.STATUS_ACTIVE else Vacancy.STATUS_ACTIVE
        vacancy.save(update_fields=['status'])
        if vacancy.status == Vacancy.STATUS_CLOSED:
            messages.success(request, f'"{vacancy.title}" endi faolsiz — ro\'yxatlarda ko\'rinmaydi.')
        else:
            messages.success(request, f'"{vacancy.title}" qayta faollashtirildi.')
    return redirect('jobs:my_postings')


@login_required
def delete_vacancy(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if request.method == 'POST':
        vacancy.delete()
        messages.success(request, "Ish o'rni o'chirildi.")
    return redirect('jobs:my_postings')


@login_required
def upgrade_tier(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    tier_choice = request.POST.get('tier')
    if request.method == 'POST' and tier_choice in (Vacancy.TIER_TOP, Vacancy.TIER_VIP):
        vacancy.requested_tier = tier_choice
        vacancy.save(update_fields=['requested_tier'])
        return redirect('jobs:payment_pending', slug=slug)
    if request.method == 'POST' and tier_choice == Vacancy.TIER_FREE:
        vacancy.tier = Vacancy.TIER_FREE
        vacancy.tier_expires_at = None
        vacancy.requested_tier = None
        vacancy.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{vacancy.title}" endi tekin tarifda.')
    return redirect('jobs:my_postings')


@login_required
def delete_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    if request.method == 'POST':
        seeker.delete()
        messages.success(request, "Rezyume o'chirildi.")
    return redirect('jobs:my_postings')


@login_required
def upgrade_tier_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    tier_choice = request.POST.get('tier')
    if request.method == 'POST' and tier_choice in (Vacancy.TIER_TOP, Vacancy.TIER_VIP):
        seeker.requested_tier = tier_choice
        seeker.save(update_fields=['requested_tier'])
        return redirect('jobs:payment_pending_seeker', pk=pk)
    if request.method == 'POST' and tier_choice == Vacancy.TIER_FREE:
        seeker.tier = Vacancy.TIER_FREE
        seeker.tier_expires_at = None
        seeker.requested_tier = None
        seeker.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{seeker.full_name}" rezyumesi endi tekin tarifda.')
    return redirect('jobs:my_postings')


# --- Custom staff admin dashboard ---

@staff_required
def admin_dashboard(request):
    stats = {
        'vacancies_count': Vacancy.objects.count(),
        'active_count': Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE).count(),
        'closed_count': Vacancy.objects.filter(status=Vacancy.STATUS_CLOSED).count(),
        'seekers_count': JobSeeker.objects.count(),
        'users_count': User.objects.count(),
        'categories_count': Category.objects.count(),
        'subscribers_count': TelegramSubscriber.objects.count(),
    }
    latest_vacancies = Vacancy.objects.select_related('category', 'posted_by').order_by('-created_at')[:5]
    latest_seekers = JobSeeker.objects.select_related('category', 'posted_by').order_by('-created_at')[:5]
    return render(request, 'jobs/admin/dashboard.html', {
        'stats': stats,
        'latest_vacancies': latest_vacancies,
        'latest_seekers': latest_seekers,
        'admin_tab': 'dashboard',
    })


@staff_required
def admin_vacancies(request):
    vacancies = Vacancy.objects.select_related('category', 'posted_by').order_by('-created_at')
    q = request.GET.get('q', '').strip()
    if q:
        vacancies = vacancies.filter(Q(title__icontains=q) | Q(company_name__icontains=q))
    paginator = Paginator(vacancies, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'jobs/admin/vacancies.html', {'vacancies': page_obj, 'query': q, 'admin_tab': 'vacancies'})


@staff_required
def admin_toggle_vacancy(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug)
    if request.method == 'POST':
        vacancy.status = Vacancy.STATUS_CLOSED if vacancy.status == Vacancy.STATUS_ACTIVE else Vacancy.STATUS_ACTIVE
        vacancy.save(update_fields=['status'])
        messages.success(request, f'"{vacancy.title}" holati yangilandi.')
    return redirect('jobs:admin_vacancies')


@staff_required
def admin_delete_vacancy(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug)
    if request.method == 'POST':
        vacancy.delete()
        messages.success(request, "Ish o'rni o'chirildi.")
    return redirect('jobs:admin_vacancies')


@staff_required
def admin_confirm_payment(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug)
    if request.method == 'POST' and vacancy.requested_tier:
        vacancy.tier = vacancy.requested_tier
        vacancy.tier_expires_at = tier_expiry(vacancy.tier)
        vacancy.requested_tier = None
        vacancy.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{vacancy.title}" endi {vacancy.tier} tarifida faol.')
    return redirect('jobs:admin_vacancies')


@staff_required
def admin_seekers(request):
    seekers = JobSeeker.objects.select_related('category', 'posted_by').order_by('-created_at')
    q = request.GET.get('q', '').strip()
    if q:
        seekers = seekers.filter(Q(full_name__icontains=q) | Q(desired_position__icontains=q))
    paginator = Paginator(seekers, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'jobs/admin/seekers.html', {'seekers': page_obj, 'query': q, 'admin_tab': 'seekers'})


@staff_required
def admin_delete_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk)
    if request.method == 'POST':
        seeker.delete()
        messages.success(request, "Rezyume o'chirildi.")
    return redirect('jobs:admin_seekers')


@staff_required
def admin_confirm_payment_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk)
    if request.method == 'POST' and seeker.requested_tier:
        seeker.tier = seeker.requested_tier
        seeker.tier_expires_at = tier_expiry(seeker.tier)
        seeker.requested_tier = None
        seeker.save(update_fields=['tier', 'tier_expires_at', 'requested_tier'])
        messages.success(request, f'"{seeker.full_name}" rezyumesi endi {seeker.tier} tarifida faol.')
    return redirect('jobs:admin_seekers')


@staff_required
def admin_categories(request):
    categories = Category.objects.all()
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        icon = request.POST.get('icon', '💼').strip()
        if name:
            Category.objects.create(name=name, slug=slugify(name), icon=icon or '💼', order=categories.count() + 1)
            messages.success(request, f'"{name}" yo\'nalishi qo\'shildi.')
            return redirect('jobs:admin_categories')
    return render(request, 'jobs/admin/categories.html', {'categories': categories, 'admin_tab': 'categories'})


@staff_required
def admin_delete_category(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        if category.vacancies.exists() or category.seekers.exists():
            messages.error(request, "Bu yo'nalishda vakansiya yoki rezyumelar bor, avval ularni o'chiring.")
        else:
            category.delete()
            messages.success(request, "Yo'nalish o'chirildi.")
    return redirect('jobs:admin_categories')


# --- Login via Telegram code ---

def phone_login(request):
    if request.user.is_authenticated:
        return redirect('jobs:home')

    if request.method == 'POST':
        phone = request.POST.get('phone', '').strip()
        if not phone.startswith('+'):
            phone = '+' + phone.lstrip('+')

        sub = TelegramSubscriber.objects.filter(phone=phone).first()
        if not sub:
            messages.error(
                request,
                "Bu raqam botga ulanmagan. Avval Telegram'da @jizzaxda_ish_bot ga /start yozib, "
                "telefon raqamingizni ulang.",
            )
            return render(request, 'jobs/phone_login.html', {'step': 'phone'})

        import random
        code = str(random.randint(100000, 999999))
        LoginCode.objects.create(phone=phone, code=code)

        if send_login_code(sub.chat_id, code):
            request.session['login_phone'] = phone
            messages.success(request, "Kod Telegram botga yuborildi.")
            return render(request, 'jobs/phone_login.html', {'step': 'code', 'phone': phone})
        else:
            messages.error(request, "Kod yuborilmadi. Botni ishga tushirib, qayta urinib ko'ring.")

    return render(request, 'jobs/phone_login.html', {'step': 'phone'})


def phone_login_verify(request):
    if request.method != 'POST':
        return redirect('jobs:phone_login')

    phone = request.session.get('login_phone') or request.POST.get('phone', '').strip()
    code = request.POST.get('code', '').strip()

    login_code = LoginCode.objects.filter(phone=phone, code=code, is_used=False).first()
    if not login_code or login_code.is_expired():
        messages.error(request, "Kod noto'g'ri yoki muddati o'tgan. Qaytadan urinib ko'ring.")
        return render(request, 'jobs/phone_login.html', {'step': 'code', 'phone': phone})

    login_code.is_used = True
    login_code.save(update_fields=['is_used'])

    user = User.objects.filter(first_name=phone).exclude(username=phone.lstrip('+')).first()
    if not user:
        username = phone.lstrip('+')
        user, created = User.objects.get_or_create(username=username, defaults={'first_name': phone})
    else:
        created = False
    auth_login(request, user)
    request.session.pop('login_phone', None)
    if created:
        messages.success(request, "Xush kelibsiz! Hisobingiz avtomatik yaratildi.")
    return redirect('jobs:home')
