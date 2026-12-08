"""Multi-currency support.

Prices are stored in Nigerian naira (NGN) in the database. Visitors see them in
their own currency (detected from their country, or chosen in the header).

Paystack can only charge a Nigerian business's customers in NGN or USD, so:
  * Nigeria          -> charged in NGN
  * everywhere else  -> charged in USD (the checkout shows the exact amount)
"""
import logging
from decimal import ROUND_HALF_UP, Decimal

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

CURRENCIES = {
    "NGN": {"symbol": "₦", "name": "Nigerian Naira", "decimals": 0},
    "USD": {"symbol": "$", "name": "US Dollar", "decimals": 2},
    "GBP": {"symbol": "£", "name": "British Pound", "decimals": 2},
    "EUR": {"symbol": "€", "name": "Euro", "decimals": 2},
    "GHS": {"symbol": "GH₵", "name": "Ghana Cedi", "decimals": 2},
    "KES": {"symbol": "KSh ", "name": "Kenyan Shilling", "decimals": 2},
    "ZAR": {"symbol": "R", "name": "South African Rand", "decimals": 2},
    "CAD": {"symbol": "CA$", "name": "Canadian Dollar", "decimals": 2},
    "AUD": {"symbol": "A$", "name": "Australian Dollar", "decimals": 2},
    "AED": {"symbol": "AED ", "name": "UAE Dirham", "decimals": 2},
}

EURO_COUNTRIES = set("AT BE HR CY EE FI FR DE GR IE IT LV LT LU MT NL PT SK SI ES AD MC SM VA ME".split())
COUNTRY_CURRENCY = {"NG": "NGN", "US": "USD", "GB": "GBP", "GH": "GHS", "KE": "KES",
                    "ZA": "ZAR", "CA": "CAD", "AU": "AUD", "AE": "AED"}

# Used only if the live exchange-rate service cannot be reached. Units per 1 USD.
FALLBACK_PER_USD = {"USD": "1", "NGN": "1500", "GBP": "0.79", "EUR": "0.92", "GHS": "12",
                    "KES": "129", "ZAR": "18", "CAD": "1.37", "AUD": "1.52", "AED": "3.6725"}
FX_URL = "https://open.er-api.com/v6/latest/USD"
_CACHE_KEY = "fx_per_usd_v1"

IP_COUNTRY_HEADERS = ("HTTP_X_VERCEL_IP_COUNTRY", "HTTP_CF_IPCOUNTRY",
                      "HTTP_CLOUDFRONT_VIEWER_COUNTRY", "HTTP_X_COUNTRY_CODE")


def _fallback():
    return {k: Decimal(v) for k, v in FALLBACK_PER_USD.items()}


def get_rates():
    """Currency units per 1 USD. Live (cached 6h), else the fallback table."""
    if not getattr(settings, "FX_LIVE", True):
        return _fallback()
    rates = cache.get(_CACHE_KEY)
    if rates:
        return rates
    try:
        resp = requests.get(FX_URL, timeout=4)
        resp.raise_for_status()
        data = resp.json().get("rates", {})
        rates = {c: Decimal(str(data[c])) for c in CURRENCIES if c in data}
        if len(rates) == len(CURRENCIES):
            cache.set(_CACHE_KEY, rates, 6 * 3600)
            return rates
    except Exception as exc:  # network down, bad JSON, etc.
        log.warning("Exchange-rate fetch failed, using fallback: %s", exc)
    rates = _fallback()
    cache.set(_CACHE_KEY, rates, 600)  # retry in 10 minutes
    return rates


def rate_from_ngn(code):
    """How many units of `code` equal 1 naira."""
    rates = get_rates()
    return rates[code] / rates["NGN"]


def quantize(amount, code="USD"):
    places = Decimal(1).scaleb(-2)  # money is always kept to 2 decimals
    return Decimal(amount).quantize(places, rounding=ROUND_HALF_UP)


def convert(amount_ngn, code):
    if code == "NGN":
        return Decimal(amount_ngn)
    return quantize(Decimal(amount_ngn) * rate_from_ngn(code), code)


def format_money(amount, code):
    meta = CURRENCIES.get(code, CURRENCIES["NGN"])
    amount = Decimal(amount)
    if meta["decimals"] == 0:
        return f"{meta['symbol']}{amount:,.0f}"
    return f"{meta['symbol']}{amount:,.2f}"


# ------------------------------------------------------------ visitor detection
def detect_country(request):
    """Two-letter country code from the hosting network's IP headers, or ''."""
    for header in IP_COUNTRY_HEADERS:
        value = request.META.get(header, "").strip().upper()
        if len(value) == 2 and value.isalpha() and value not in ("XX", "T1"):
            return value
    return ""


def currency_for_country(code):
    if code in COUNTRY_CURRENCY:
        return COUNTRY_CURRENCY[code]
    if code in EURO_COUNTRIES:
        return "EUR"
    return "USD" if code else "NGN"


def get_currency(request):
    chosen = request.session.get("currency")
    if chosen in CURRENCIES:
        return chosen
    return currency_for_country(detect_country(request))


def charge_currency(display_code):
    """The currency Paystack actually charges in for this visitor."""
    if display_code == "NGN":
        return "NGN"
    if getattr(settings, "CHARGE_FOREIGN_IN_USD", True):
        return "USD"
    return "NGN"  # international cards are still accepted in naira
