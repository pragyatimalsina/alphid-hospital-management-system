from django import template

register = template.Library()

@register.filter
def to_npr(value):
    try:
        # Cast to float, format with commas and 2 decimal places
        # Then prefix with Rs.
        return f"Rs. {float(value):,.2f}"
    except (ValueError, TypeError):
        return f"Rs. {value}"
