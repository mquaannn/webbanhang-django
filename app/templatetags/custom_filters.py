from django import template

register = template.Library()

@register.filter(name='currency')
def currency(value):
    try:
        value = int(float(value))
        return "{:,}".format(value).replace(',', '.')
    except (ValueError, TypeError):
        return value
