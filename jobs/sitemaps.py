from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Vacancy


class VacancySitemap(Sitemap):
    changefreq = 'daily'
    priority = 0.8

    def items(self):
        return Vacancy.objects.filter(status=Vacancy.STATUS_ACTIVE)

    def lastmod(self, obj):
        return obj.created_at


class StaticViewSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.6

    def items(self):
        return ['jobs:home', 'jobs:vacancy_list', 'jobs:seeker_list', 'jobs:about', 'jobs:contact']

    def location(self, item):
        return reverse(item)
