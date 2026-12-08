from decimal import Decimal

from .models import ShippingZone


def find_zone(country):
    """Most specific active zone for a country code; the '*' zone is the fallback."""
    zones = list(ShippingZone.objects.filter(is_active=True))
    for z in zones:
        if country in z.country_list:
            return z
    for z in zones:
        if "*" in z.country_list:
            return z
    return None


def shipping_for(country, subtotal_ngn):
    """Return (fee_in_ngn, zone_or_None)."""
    zone = find_zone(country)
    if zone is None:
        return Decimal("0"), None
    if zone.free_over and Decimal(subtotal_ngn) >= zone.free_over:
        return Decimal("0"), zone
    return zone.fee, zone
