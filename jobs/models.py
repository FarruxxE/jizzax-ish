from django.conf import settings
from django.db import models
from django.urls import reverse


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(max_length=10, default='💼')
    order = models.PositiveSmallIntegerField(default=0)
    keywords = models.CharField(max_length=500, blank=True, help_text="Qidiruvda topilishi uchun kasb nomlari, vergul bilan ajratilgan")

    class Meta:
        ordering = ['order', 'name']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name


class Vacancy(models.Model):
    SALARY_MONTHLY = 'MONTHLY'
    SALARY_DAILY = 'DAILY'
    SALARY_HOURLY = 'HOURLY'
    SALARY_NEGOTIABLE = 'NEGOTIABLE'
    SALARY_CHOICES = [
        (SALARY_MONTHLY, "Oylik"),
        (SALARY_DAILY, "Kunlik"),
        (SALARY_HOURLY, "Soatlik"),
        (SALARY_NEGOTIABLE, "Kelishilgan holda"),
    ]

    WORK_FULL_TIME = 'FULL_TIME'
    WORK_PART_TIME = 'PART_TIME'
    WORK_SHIFT = 'SHIFT'
    WORK_REMOTE = 'REMOTE'
    WORK_INTERNSHIP = 'INTERNSHIP'
    WORK_TYPE_CHOICES = [
        (WORK_FULL_TIME, "To'liq stavka"),
        (WORK_PART_TIME, "Yarim stavka"),
        (WORK_SHIFT, "Smenali"),
        (WORK_REMOTE, "Masofaviy"),
        (WORK_INTERNSHIP, "Amaliyot/stajirovka"),
    ]

    STATUS_ACTIVE = 'ACTIVE'
    STATUS_CLOSED = 'CLOSED'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Faol'),
        (STATUS_CLOSED, 'Yopilgan'),
    ]

    TIER_FREE = 'FREE'
    TIER_TOP = 'TOP'
    TIER_VIP = 'VIP'
    TIER_CHOICES = [
        (TIER_FREE, "Tekin"),
        (TIER_TOP, "TOP"),
        (TIER_VIP, "VIP"),
    ]
    TIER_PRICES = {
        TIER_FREE: 0,
        TIER_TOP: 10000,
        TIER_VIP: 15000,
    }

    title = models.CharField(max_length=150)
    slug = models.SlugField(max_length=180, unique=True)
    category = models.ForeignKey(Category, related_name='vacancies', on_delete=models.CASCADE)
    company_name = models.CharField(max_length=150)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='vacancies')

    description = models.TextField()
    requirements = models.TextField(blank=True)
    benefits = models.TextField(blank=True)

    salary_type = models.CharField(max_length=12, choices=SALARY_CHOICES, default=SALARY_MONTHLY)
    salary_min = models.PositiveIntegerField(null=True, blank=True)
    salary_max = models.PositiveIntegerField(null=True, blank=True)

    work_type = models.CharField(max_length=12, choices=WORK_TYPE_CHOICES, default=WORK_FULL_TIME)
    work_start = models.TimeField(null=True, blank=True)
    work_end = models.TimeField(null=True, blank=True)
    days_per_week = models.PositiveSmallIntegerField(default=6)
    positions_count = models.PositiveSmallIntegerField(default=1)

    address = models.CharField(max_length=255)

    age_min = models.PositiveSmallIntegerField(null=True, blank=True)
    age_max = models.PositiveSmallIntegerField(null=True, blank=True)

    phone = models.CharField(max_length=30)
    telegram = models.CharField(max_length=100, blank=True)

    is_urgent = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    views_count = models.PositiveIntegerField(default=0)

    tier = models.CharField(max_length=6, choices=TIER_CHOICES, default=TIER_FREE)
    tier_expires_at = models.DateTimeField(null=True, blank=True)
    requested_tier = models.CharField(max_length=6, choices=TIER_CHOICES, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_urgent', '-is_featured', '-created_at']
        verbose_name_plural = 'Vacancies'

    def __str__(self):
        return f'{self.title} — {self.company_name}'

    def get_absolute_url(self):
        return reverse('jobs:vacancy_detail', args=[self.slug])

    @property
    def salary_display(self):
        if self.salary_type == self.SALARY_NEGOTIABLE or not self.salary_min:
            return "Kelishilgan holda"
        unit = {self.SALARY_MONTHLY: "so'm/oy", self.SALARY_DAILY: "so'm/kun", self.SALARY_HOURLY: "so'm/soat"}[self.salary_type]
        if self.salary_max and self.salary_max != self.salary_min:
            return f'{self.salary_min:,} – {self.salary_max:,} {unit}'.replace(',', ' ')
        return f'{self.salary_min:,} {unit}'.replace(',', ' ')

    @property
    def schedule_display(self):
        if self.work_start and self.work_end:
            return f'{self.work_start.strftime("%H:%M")}–{self.work_end.strftime("%H:%M")}, haftada {self.days_per_week} kun'
        return f'Haftada {self.days_per_week} kun'

    @property
    def effective_tier(self):
        if self.tier in (self.TIER_TOP, self.TIER_VIP) and self.tier_expires_at:
            from django.utils import timezone
            if timezone.now() > self.tier_expires_at:
                return self.TIER_FREE
        return self.tier

    @property
    def age_range_display(self):
        if self.age_min and self.age_max:
            return f'{self.age_min}–{self.age_max} yosh'
        if self.age_min:
            return f'{self.age_min} yoshdan'
        if self.age_max:
            return f'{self.age_max} yoshgacha'
        return None


class JobSeeker(models.Model):
    full_name = models.CharField(max_length=150)
    category = models.ForeignKey(Category, related_name='seekers', on_delete=models.CASCADE)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='seeker_profiles')
    desired_position = models.CharField(max_length=150)
    experience_years = models.PositiveSmallIntegerField(default=0)
    expected_salary = models.PositiveIntegerField(null=True, blank=True)
    phone = models.CharField(max_length=30)
    bio = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    tier = models.CharField(max_length=6, choices=Vacancy.TIER_CHOICES, default=Vacancy.TIER_FREE)
    tier_expires_at = models.DateTimeField(null=True, blank=True)
    requested_tier = models.CharField(max_length=6, choices=Vacancy.TIER_CHOICES, null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.full_name} — {self.desired_position}'

    @property
    def expected_salary_display(self):
        if not self.expected_salary:
            return None
        return f'{self.expected_salary:,}'.replace(',', ' ')

    @property
    def effective_tier(self):
        if self.tier in (Vacancy.TIER_TOP, Vacancy.TIER_VIP) and self.tier_expires_at:
            from django.utils import timezone
            if timezone.now() > self.tier_expires_at:
                return Vacancy.TIER_FREE
        return self.tier


class TelegramSubscriber(models.Model):
    chat_id = models.BigIntegerField(unique=True)
    username = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.username or str(self.chat_id)


class LoginCode(models.Model):
    phone = models.CharField(max_length=30, db_index=True)
    code = models.CharField(max_length=6)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def is_expired(self):
        from django.utils import timezone
        return (timezone.now() - self.created_at).total_seconds() > 300

    def __str__(self):
        return f'{self.phone} — {self.code}'
