from .translations import TRANSLATIONS, LANGUAGES


def language(request):
    lang = request.COOKIES.get('lang', 'uz')
    if lang not in TRANSLATIONS:
        lang = 'uz'
    return {
        't': TRANSLATIONS[lang],
        'current_lang': lang,
        'languages': LANGUAGES,
    }
