from django.conf import settings

from .cart import Cart
from .currency import CURRENCIES, get_currency
from .models import Category


def cart_and_categories(request):
    return {
        "cart_count": Cart(request).count(),
        "nav_categories": Category.objects.all(),
        "SHOP_NAME": settings.SHOP_NAME,
        "currency": get_currency(request),
        "currency_choices": [(code, meta["symbol"].strip(), meta["name"]) for code, meta in CURRENCIES.items()],
    }
