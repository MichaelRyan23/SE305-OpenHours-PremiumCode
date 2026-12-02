from django import template

register = template.Library()


@register.filter
def dictlookup(mapping, key):
    return mapping.get(key, [])
