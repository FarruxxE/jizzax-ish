import random
from datetime import time

from django.core.management.base import BaseCommand
from django.utils.text import slugify

from jobs.models import Category, Vacancy, JobSeeker

CATEGORIES = [
    {'name': 'Qurilish', 'icon': '🏗️', 'order': 1, 'keywords': "quruvchi, binokor, malyar, shtukatur, payvandchi, svarshik, plitkachi, boyoqchi, tomchi, prorab, brigadir"},
    {'name': 'Savdo', 'icon': '🛒', 'order': 2, 'keywords': "sotuvchi, konsultant, kassir, menejer, merchandayzer, do'kon, market, sklad, ombor"},
    {'name': "Ta'lim", 'icon': '📚', 'order': 3, 'keywords': "o'qituvchi, ustoz, repetitor, tarbiyachi, bog'cha, maktab, professor, dotsent, murabbiy"},
    {'name': 'Tibbiyot', 'icon': '🏥', 'order': 4, 'keywords': "shifokor, doktor, hamshira, farmatsevt, dorixona, stomatolog, tish shifokori, akusher, feldsher"},
    {'name': 'IT va dasturlash', 'icon': '💻', 'order': 5, 'keywords': "dasturchi, dasturlash, IT, kompyuter, SMM, dizayner, veb, frontend, backend, texnik, sistema administratori"},
    {'name': 'Oshxona va restoran', 'icon': '🍽️', 'order': 6, 'keywords': "oshpaz, ofitsiant, barmen, konditer, non yopuvchi, kafe, restoran, fast-food"},
    {'name': 'Transport', 'icon': '🚚', 'order': 7, 'keywords': "haydovchi, yuk mashinasi, taksi, kuryer, ekspeditor, avtobus"},
    {'name': 'Ishlab chiqarish', 'icon': '🏭', 'order': 8, 'keywords': "fabrika, zavod, ishchi, operator, elektrik, tikuvchi, stanok, sex"},
    {'name': 'Ofis va boshqaruv', 'icon': '💼', 'order': 9, 'keywords': "menejer, direktor, kotib, sekretar, ofis, mudir, rahbar, koordinator, HR"},
    {'name': "Qishloq xo'jaligi", 'icon': '🌾', 'order': 10, 'keywords': "fermer, dehqon, chorvachilik, bog'bon, traktorchi, agronom"},
    {'name': "Go'zallik va salomatlik", 'icon': '💇', 'order': 11, 'keywords': "sartarosh, kosmetolog, massajist, manikyur, salon, go'zallik"},
    {'name': 'Ustalar', 'icon': '🔧', 'order': 12, 'keywords': "santexnik, elektrik, mexanik, avtomexanik, kondinsioner, mebel, usta, ta'mirlash"},
]

ADDRESSES = [
    "Jizzax sh., Sharof Rashidov ko'chasi",
    "Jizzax sh., Istiqlol ko'chasi",
    "Jizzax sh., Mustaqillik shoh ko'chasi",
    "Jizzax sh., Amir Temur ko'chasi",
    "Jizzax sh., Bunyodkor ko'chasi",
    "Jizzax sh., Do'stlik ko'chasi",
    "Jizzax sh., Markaziy bozor hududi",
    "Jizzax sh., Yangi shahar mavzesi",
]

# (title, company, description, requirements, benefits)
VACANCY_TEMPLATES = {
    'Qurilish': [
        ("Bricklayer / G'isht teruvchi", "Bunyodkor Qurilish MChJ"),
        ("Malyar-shtukatur", "Vodiy Qurilish Servis"),
        ("Payvandchi (svarshik)", "Zarafshon Qurilish"),
        ("Qurilish brigadiri", "Jizzax Ta'mir Guruhi"),
        ("Elektromontyor", "Nur Elektromontaj"),
        ("Beton quyuvchi ishchi", "Bunyodkor Qurilish MChJ"),
    ],
    'Savdo': [
        ("Sotuvchi-konsultant", "Mega Savdo Markazi"),
        ("Kassir", "Yulduz Supermarket"),
        ("Ombor xodimi", "Barakatli Savdo"),
        ("Do'kon menejeri", "Mega Savdo Markazi"),
        ("Merchandayzer", "Vodiy Trade"),
    ],
    "Ta'lim": [
        ("Ingliz tili o'qituvchisi", "Bilim Nuri O'quv Markazi"),
        ("Matematika fani o'qituvchisi", "Iqbol Maktabgacha va Maktab"),
        ("Bolalar bog'chasi tarbiyachisi", "Quyoshcha Bog'chasi"),
        ("Repetitor (individual)", "Bilim Nuri O'quv Markazi"),
        ("Musiqa o'qituvchisi", "San'at Maktabi"),
    ],
    'Tibbiyot': [
        ("Hamshira", "Shifo Tibbiyot Markazi"),
        ("Stomatolog", "Dento Klinika"),
        ("Farmatsevt", "Salomatlik Dorixonasi"),
        ("Umumiy amaliyot shifokori", "Shifo Tibbiyot Markazi"),
    ],
    'IT va dasturlash': [
        ("Frontend dasturchi", "DigitalHub Jizzax"),
        ("SMM mutaxassisi", "Ranglar Reklama Agentligi"),
        ("Kompyuter ustasi", "TexnoServis"),
        ("1C dasturchisi", "Hisob-Kitob IT"),
    ],
    'Oshxona va restoran': [
        ("Oshpaz", "Vodiy Taomlari Restorani"),
        ("Ofitsiant", "Shaharcha Kafe"),
        ("Bar-ofitsiant", "Vodiy Taomlari Restorani"),
        ("Pitsa-mastер", "Italiano Pizza"),
        ("Idish yuvuvchi", "Shaharcha Kafe"),
    ],
    'Transport': [
        ("Haydovchi (B toifa)", "Tez Yetkazib Berish Servisi"),
        ("Kuryer (avtomobilda)", "Tez Yetkazib Berish Servisi"),
        ("Yuk mashinasi haydovchisi", "Zarafshon Logistika"),
        ("Taksi haydovchisi", "Jizzax Taxi"),
    ],
    'Ishlab chiqarish': [
        ("Fabrika ishchisi", "Vodiy Tekstil"),
        ("Tikuvchi", "Vodiy Tekstil"),
        ("Non yopuvchi", "Baraka Non Kombinati"),
        ("Sifat nazoratchisi", "Vodiy Tekstil"),
        ("Elektrik (fabrikada)", "Zarafshon Ishlab Chiqarish"),
    ],
    'Ofis va boshqaruv': [
        ("Buxgalter", "Ishonch Savdo Guruhi"),
        ("HR-menejer", "DigitalHub Jizzax"),
        ("Ofis-menejer / kotib", "Ishonch Savdo Guruhi"),
        ("Sotuv menejeri", "Mega Savdo Markazi"),
    ],
    "Qishloq xo'jaligi": [
        ("Fermer xo'jaligi ishchisi", "Vodiy Agro"),
        ("Traktorchi", "Vodiy Agro"),
        ("Bog'bon", "Yashil Vodiy Fermer Xo'jaligi"),
    ],
    "Go'zallik va salomatlik": [
        ("Sartarosh", "Style Beauty Salon"),
        ("Manikyur ustasi", "Style Beauty Salon"),
        ("Fitnes murabbiy", "PowerGym Jizzax"),
        ("Massajist", "Salomatlik Markazi"),
    ],
    'Ustalar': [
        ("Santexnik", "TexnoServis"),
        ("Kondinsioner ustasi", "SovuqHavo Servis"),
        ("Mebel ustasi", "Uy Mebeli Ustaxonasi"),
        ("Avtomexanik", "AvtoYordam Servis"),
    ],
}

SALARY_RANGES = {
    'Qurilish': {'MONTHLY': (2500000, 4500000), 'DAILY': (100000, 200000)},
    'Savdo': {'MONTHLY': (2200000, 3500000)},
    "Ta'lim": {'MONTHLY': (2800000, 5000000), 'HOURLY': (30000, 50000)},
    'Tibbiyot': {'MONTHLY': (3500000, 7000000)},
    'IT va dasturlash': {'MONTHLY': (4500000, 10000000)},
    'Oshxona va restoran': {'MONTHLY': (2300000, 3800000)},
    'Transport': {'MONTHLY': (2800000, 4500000)},
    'Ishlab chiqarish': {'MONTHLY': (2300000, 3800000), 'DAILY': (90000, 150000)},
    'Ofis va boshqaruv': {'MONTHLY': (3200000, 6000000)},
    "Qishloq xo'jaligi": {'MONTHLY': (2000000, 3000000), 'DAILY': (70000, 120000)},
    "Go'zallik va salomatlik": {'MONTHLY': (2200000, 3800000)},
    'Ustalar': {'MONTHLY': (2500000, 4000000), 'DAILY': (100000, 180000)},
}

WORK_TYPES = [Vacancy.WORK_FULL_TIME, Vacancy.WORK_FULL_TIME, Vacancy.WORK_FULL_TIME, Vacancy.WORK_PART_TIME, Vacancy.WORK_SHIFT]

SEEKER_NAMES = [
    ("Dilshod Rahimov", "Qurilish", "Payvandchi", 5),
    ("Malika Yusupova", "Savdo", "Sotuvchi-konsultant", 3),
    ("Aziz Karimov", "IT va dasturlash", "Frontend dasturchi", 2),
    ("Nodira Tosheva", "Ta'lim", "Ingliz tili o'qituvchisi", 4),
    ("Sardor Ergashev", "Transport", "Haydovchi", 7),
    ("Gulnora Xolova", "Tibbiyot", "Hamshira", 6),
    ("Jasur Nazarov", "Ustalar", "Santexnik", 8),
    ("Sevara Abdullayeva", "Ofis va boshqaruv", "Buxgalter", 3),
    ("Bekzod Umarov", "Oshxona va restoran", "Oshpaz", 5),
    ("Feruza Qodirova", "Go'zallik va salomatlik", "Sartarosh", 4),
]


class Command(BaseCommand):
    help = 'Seed Jizzax Ish with categories, vacancies, and job seekers.'

    def handle(self, *args, **options):
        cat_objs = {}
        for data in CATEGORIES:
            slug = slugify(data['name'])
            cat, _ = Category.objects.update_or_create(
                slug=slug, defaults={
                    'name': data['name'], 'icon': data['icon'], 'order': data['order'],
                    'keywords': data.get('keywords', ''),
                },
            )
            cat_objs[data['name']] = cat

        created = 0
        for cat_name, templates in VACANCY_TEMPLATES.items():
            category = cat_objs[cat_name]
            ranges = SALARY_RANGES[cat_name]
            for i, (title, company) in enumerate(templates):
                salary_type = random.choice(list(ranges.keys()))
                lo, hi = ranges[salary_type]
                salary_min = round(random.randint(lo, hi) / 10000) * 10000
                salary_max = round(random.randint(salary_min, hi) / 10000) * 10000

                work_type = random.choice(WORK_TYPES)
                has_hours = work_type in (Vacancy.WORK_FULL_TIME, Vacancy.WORK_PART_TIME, Vacancy.WORK_SHIFT)
                if work_type == Vacancy.WORK_PART_TIME:
                    work_start, work_end, days = time(9, 0), time(14, 0), random.choice([5, 6])
                elif work_type == Vacancy.WORK_SHIFT:
                    work_start, work_end, days = time(8, 0), time(20, 0), random.choice([3, 4])
                else:
                    work_start, work_end, days = time(9, 0), time(18, 0), random.choice([5, 6])

                base_slug = slugify(f'{title}-{company}-{i}')
                description = (
                    f"{company} jamoasiga \"{title}\" lavozimi bo'yicha mas'uliyatli va mehnatsevar xodim talab qilinadi. "
                    f"Ish joyi zamonaviy jihozlar bilan ta'minlangan, jamoa do'stona muhitda ishlaydi."
                )
                requirements = (
                    "Tegishli sohada tajriba (kamida boshlang'ich daraja); "
                    "mas'uliyatlilik va vaqtida kelish; jamoada ishlay olish qobiliyati."
                )
                benefits = "Rasmiy ishga joylashish, ijtimoiy kafolatlar, dam olish kunlari, qulay ish sharoiti."

                Vacancy.objects.update_or_create(
                    slug=base_slug,
                    defaults=dict(
                        title=title, category=category, company_name=company,
                        description=description, requirements=requirements, benefits=benefits,
                        salary_type=salary_type, salary_min=salary_min, salary_max=salary_max,
                        work_type=work_type,
                        work_start=work_start if has_hours else None,
                        work_end=work_end if has_hours else None,
                        days_per_week=days,
                        address=random.choice(ADDRESSES),
                        phone=f'+998 9{random.randint(0,9)} {random.randint(100,999)} {random.randint(10,99)} {random.randint(10,99)}',
                        telegram='',
                        is_urgent=(i == 0),
                        is_featured=(i <= 1),
                    ),
                )
                created += 1

        for name, cat_name, position, exp in SEEKER_NAMES:
            JobSeeker.objects.update_or_create(
                full_name=name,
                defaults=dict(
                    category=cat_objs[cat_name],
                    desired_position=position,
                    experience_years=exp,
                    expected_salary=random.randint(2500000, 5000000),
                    phone=f'+998 9{random.randint(0,9)} {random.randint(100,999)} {random.randint(10,99)} {random.randint(10,99)}',
                    bio=f"{position} sohasida {exp} yillik tajribaga egaman. Mas'uliyatli va vaqtida ishlashni yoqtiraman.",
                ),
            )

        self.stdout.write(self.style.SUCCESS(
            f'Tayyor: {len(cat_objs)} kategoriya, {created} vakansiya, {len(SEEKER_NAMES)} ish izlovchi.'
        ))
