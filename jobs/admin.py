from django.contrib import admin

from .models import Category, Vacancy, JobSeeker, TelegramSubscriber


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'icon', 'order')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Vacancy)
class VacancyAdmin(admin.ModelAdmin):
    list_display = ('title', 'company_name', 'category', 'salary_display', 'status', 'is_urgent', 'is_featured', 'created_at')
    list_filter = ('status', 'category', 'work_type', 'salary_type', 'is_urgent', 'is_featured')
    search_fields = ('title', 'company_name')
    prepopulated_fields = {'slug': ('title',)}


@admin.register(JobSeeker)
class JobSeekerAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'desired_position', 'category', 'experience_years', 'phone', 'created_at')
    list_filter = ('category',)


@admin.register(TelegramSubscriber)
class TelegramSubscriberAdmin(admin.ModelAdmin):
    list_display = ('username', 'chat_id', 'created_at')
