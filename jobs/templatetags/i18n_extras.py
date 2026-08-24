from django import template

from jobs.translations import category_name

register = template.Library()


@register.simple_tag(takes_context=True)
def cat_name(context, category):
    lang = context.get('current_lang', 'uz')
    return category_name(category, lang)
