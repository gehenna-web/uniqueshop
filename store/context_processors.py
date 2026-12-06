from django.conf import settings

from .cart import Cart
from .models import Category


def cart_and_categories(request):
    return {
        "cart_count": Cart(request).count(),
        "nav_categories": Category.objects.all(),
        "SHOP_NAME": settings.SHOP_NAME,
        "CURRENCY": settings.CURRENCY_SYMBOL,
    }
