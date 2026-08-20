from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.utils.text import slugify

from .models import Category, Vacancy, JobSeeker, TelegramSubscriber, LoginCode
from .telegram_notify import notify_new_vacancy, send_login_code

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff)


def home(request):
    categories = Category.objects.all()
    urgent = Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE, is_urgent=True)[:6]
    featured = Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE, is_featured=True)[:8]
    latest = Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE)[:8]
    seekers = JobSeeker.objects.all()[:4]
    stats = {
        'vacancies_count': Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE).count(),
        'companies_count': Vacancy.objects.values('company_name').distinct().count(),
        'categories_count': Category.objects.count(),
        'seekers_count': JobSeeker.objects.count(),
    }
    return render(request, 'jobs/home.html', {
        'categories': categories,
        'urgent': urgent,
        'featured': featured,
        'latest': latest,
        'seekers': seekers,
        'stats': stats,
    })


def vacancy_list(request):
    vacancies = Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE).select_related('category')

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
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        telegram = request.POST.get('telegram', '').strip()

        if title and company_name and category_id and description and address and phone:
            category = get_object_or_404(Category, pk=category_id)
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
                days_per_week=days_per_week, address=address, phone=phone, telegram=telegram,
                posted_by=request.user,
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
            messages.success(request, "Ish o'rningiz muvaffaqiyatli joylandi!")
            return redirect(vacancy.get_absolute_url())
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/post_job.html', {'categories': categories})


def seeker_list(request):
    seekers = JobSeeker.objects.select_related('category')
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
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        category_id = request.POST.get('category')
        desired_position = request.POST.get('desired_position', '').strip()
        experience_years = request.POST.get('experience_years') or 0
        expected_salary = request.POST.get('expected_salary') or None
        phone = request.POST.get('phone', '').strip()
        bio = request.POST.get('bio', '').strip()

        if full_name and category_id and desired_position and phone:
            category = get_object_or_404(Category, pk=category_id)
            seeker = JobSeeker.objects.create(
                full_name=full_name, category=category, desired_position=desired_position,
                experience_years=experience_years, expected_salary=expected_salary,
                phone=phone, bio=bio, posted_by=request.user,
            )
            matches = Vacancy.objects.filter(category=category, status=Vacancy.STATUS_ACTIVE)[:6]
            return render(request, 'jobs/resume_matches.html', {'seeker': seeker, 'matches': matches})
        else:
            messages.error(request, "Iltimos, barcha majburiy maydonlarni to'ldiring.")

    return render(request, 'jobs/post_resume.html', {'categories': categories})


def about(request):
    return render(request, 'jobs/about.html')


def contact(request):
    return render(request, 'jobs/contact.html')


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
def delete_vacancy(request, slug):
    vacancy = get_object_or_404(Vacancy, slug=slug, posted_by=request.user)
    if request.method == 'POST':
        vacancy.delete()
        messages.success(request, "Ish o'rni o'chirildi.")
    return redirect('jobs:my_postings')


@login_required
def delete_seeker(request, pk):
    seeker = get_object_or_404(JobSeeker, pk=pk, posted_by=request.user)
    if request.method == 'POST':
        seeker.delete()
        messages.success(request, "Rezyume o'chirildi.")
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
