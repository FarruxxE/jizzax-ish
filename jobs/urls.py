from django.urls import path

from . import views

app_name = 'jobs'

urlpatterns = [
    path('', views.home, name='home'),
    path('vakansiyalar/', views.vacancy_list, name='vacancy_list'),
    path('vakansiyalar/<slug:slug>/', views.vacancy_detail, name='vacancy_detail'),
    path('vakansiya-joylash/', views.post_job, name='post_job'),
    path('vakansiya-joylash/<slug:slug>/tolov/', views.payment_pending, name='payment_pending'),
    path('vakansiya-joylash/<slug:slug>/tolov/demo/', views.confirm_payment_demo, name='confirm_payment_demo'),
    path('vakansiya-joylash/<slug:slug>/tolov/stripe/', views.stripe_checkout, name='stripe_checkout'),
    path('vakansiya-joylash/<slug:slug>/tolov/stripe/success/', views.stripe_success, name='stripe_success'),
    path('ish-izlovchilar/', views.seeker_list, name='seeker_list'),
    path('rezyume-joylash/', views.post_resume, name='post_resume'),
    path('rezyume/<int:pk>/tolov/', views.payment_pending_seeker, name='payment_pending_seeker'),
    path('rezyume/<int:pk>/tolov/demo/', views.confirm_payment_demo_seeker, name='confirm_payment_demo_seeker'),
    path('rezyume/<int:pk>/tolov/stripe/', views.stripe_checkout_seeker, name='stripe_checkout_seeker'),
    path('rezyume/<int:pk>/tolov/stripe/success/', views.stripe_success_seeker, name='stripe_success_seeker'),
    path('biz-haqimizda/', views.about, name='about'),
    path('aloqa/', views.contact, name='contact'),
    path('foydalanish-shartlari/', views.terms, name='terms'),
    path('maxfiylik-siyosati/', views.privacy, name='privacy'),
    path('set-language/', views.set_language, name='set_language'),
    path('royxatdan-otish/', views.register, name='register'),
    path('kirish/', views.login_view, name='login'),
    path('kod-bilan-kirish/', views.phone_login, name='phone_login'),
    path('kod-bilan-kirish/tasdiqlash/', views.phone_login_verify, name='phone_login_verify'),
    path('chiqish/', views.logout_view, name='logout'),
    path('mening-elonlarim/', views.my_postings, name='my_postings'),
    path('vakansiyalar/<slug:slug>/ochirish/', views.delete_vacancy, name='delete_vacancy'),
    path('vakansiyalar/<slug:slug>/holat/', views.toggle_vacancy, name='toggle_vacancy'),
    path('vakansiyalar/<slug:slug>/tarif-oshirish/', views.upgrade_tier, name='upgrade_tier'),
    path('rezyume/<int:pk>/ochirish/', views.delete_seeker, name='delete_seeker'),
    path('rezyume/<int:pk>/tarif-oshirish/', views.upgrade_tier_seeker, name='upgrade_tier_seeker'),

    path('boshqaruv/', views.admin_dashboard, name='admin_dashboard'),
    path('boshqaruv/vakansiyalar/', views.admin_vacancies, name='admin_vacancies'),
    path('boshqaruv/vakansiyalar/<slug:slug>/holat/', views.admin_toggle_vacancy, name='admin_toggle_vacancy'),
    path('boshqaruv/vakansiyalar/<slug:slug>/ochirish/', views.admin_delete_vacancy, name='admin_delete_vacancy'),
    path('boshqaruv/vakansiyalar/<slug:slug>/tolov-tasdiqlash/', views.admin_confirm_payment, name='admin_confirm_payment'),
    path('boshqaruv/rezyumelar/', views.admin_seekers, name='admin_seekers'),
    path('boshqaruv/rezyumelar/<int:pk>/ochirish/', views.admin_delete_seeker, name='admin_delete_seeker'),
    path('boshqaruv/rezyumelar/<int:pk>/tolov-tasdiqlash/', views.admin_confirm_payment_seeker, name='admin_confirm_payment_seeker'),
    path('boshqaruv/yonalishlar/', views.admin_categories, name='admin_categories'),
    path('boshqaruv/yonalishlar/<int:pk>/ochirish/', views.admin_delete_category, name='admin_delete_category'),
]
