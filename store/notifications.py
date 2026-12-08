"""Alerts and emails.

When an order is VERIFIED as paid:
  * you (the owner) get a Telegram message and/or an email
  * the customer gets a receipt email
Nothing here can break a payment: every send is wrapped and failures are only logged.

Set these in Vercel > Settings > Environment Variables (all optional):
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID     -> Telegram alert to your phone
  EMAIL_HOST_USER, EMAIL_HOST_PASSWORD     -> email sending (e.g. Gmail + app password)
  ALERT_EMAIL_TO                           -> where YOUR alert goes (default: EMAIL_HOST_USER)
  EMAIL_HOST, EMAIL_PORT                   -> only if not Gmail (defaults smtp.gmail.com / 587)
"""
import logging
import os

import requests
from django.conf import settings
from django.core.mail import EmailMessage, get_connection

from .countries import COUNTRY_NAMES
from .currency import format_money

log = logging.getLogger(__name__)


def _setting(name):
    return os.environ.get(name) or getattr(settings, name, "") or ""


# ---------------------------------------------------------------- channels
def _send_email(to, subject, body):
    user, password = _setting("EMAIL_HOST_USER"), _setting("EMAIL_HOST_PASSWORD")
    if not (user and password and to):
        return False
    try:
        connection = get_connection(
            backend="django.core.mail.backends.smtp.EmailBackend",
            host=os.environ.get("EMAIL_HOST", "smtp.gmail.com"),
            port=int(os.environ.get("EMAIL_PORT", "587")),
            username=user, password=password, use_tls=True, timeout=10)
        EmailMessage(subject, body, from_email=f"Unique Shop <{user}>", to=[to],
                     connection=connection).send(fail_silently=False)
        return True
    except Exception as exc:
        log.warning("Email to %s failed: %s", to, exc)
        return False


def _send_telegram(text):
    token, chat_id = _setting("TELEGRAM_BOT_TOKEN"), _setting("TELEGRAM_CHAT_ID")
    if not (token and chat_id):
        return False
    try:
        resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                             json={"chat_id": chat_id, "text": text,
                                   "disable_web_page_preview": True}, timeout=8)
        if resp.status_code != 200:
            log.warning("Telegram alert failed: %s %s", resp.status_code, resp.text[:200])
            return False
        return True
    except Exception as exc:
        log.warning("Telegram alert failed: %s", exc)
        return False


# ------------------------------------------------------------------ helpers
def _lines(order):
    rows = []
    for i in order.items.all():
        size = f" (size {i.size})" if i.size else ""
        rows.append(f" - {i.quantity} x {i.product_name}{size}")
    return "\n".join(rows)


def _amount(order):
    return f"{format_money(order.amount_to_charge, order.currency)} {order.currency}"


def _admin_link(order):
    base = (getattr(settings, "SITE_URL", "") or "").rstrip("/")
    return f"{base}/admin/store/order/{order.pk}/change/" if base else ""


# --------------------------------------------------------------- the alerts
def owner_alert(order):
    """Tell the shop owner that an order has just been paid."""
    country = COUNTRY_NAMES.get(order.country, order.country)
    text = (
        f"NEW PAID ORDER {order.reference}\n\n"
        f"Amount: {_amount(order)}\n"
        f"Customer: {order.full_name}\n"
        f"Phone: {order.phone}\n"
        f"Email: {order.email}\n\n"
        f"Items:\n{_lines(order)}\n\n"
        f"Deliver to:\n{order.address}, {order.city}, {order.state}, {country}\n"
        f"Delivery fee included: {format_money(order.shipping_fee, 'NGN')}\n\n"
        f"Open order: {_admin_link(order)}"
    )
    _send_telegram(text)
    owner_email = os.environ.get("ALERT_EMAIL_TO") or _setting("EMAIL_HOST_USER")
    _send_email(owner_email, f"New paid order {order.reference} - {_amount(order)}", text)


def order_confirmed(order):
    """Called once, the moment an order flips to paid."""
    owner_alert(order)
    _send_email(
        order.email, f"Order {order.reference} confirmed - Unique Shop",
        f"Hi {order.full_name},\n\nThank you! Your payment was verified and your order is confirmed.\n\n"
        f"{_lines(order)}\n\nTotal paid: {_amount(order)}\n"
        f"Delivering to: {order.address}, {order.city}, {order.state}\n\n"
        f"Order number: {order.reference}\nTrack it any time on our site under 'Track an order'.\n- Unique Shop")


def order_shipped(order):
    track = (f"\nCourier: {order.courier}\nTracking number: {order.tracking_number}\n"
             if order.tracking_number else "")
    _send_email(order.email, f"Your order {order.reference} is on its way",
                f"Hi {order.full_name},\n\nGood news, your order has shipped.{track}\n- Unique Shop")
