"""Customer emails. Sent only when email is configured (EMAIL_HOST_USER set)."""
import logging

from django.conf import settings
from django.core.mail import send_mail

from .currency import format_money

log = logging.getLogger(__name__)


def _enabled():
    return bool(getattr(settings, "EMAIL_HOST_USER", ""))


def _send(order, subject, body):
    if not _enabled():
        return
    try:
        send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None) or settings.EMAIL_HOST_USER,
                  [order.email], fail_silently=True)
    except Exception as exc:  # never let email break a payment
        log.warning("Could not send email for %s: %s", order.reference, exc)


def order_confirmed(order):
    lines = "\n".join(f" - {i.quantity} x {i.product_name}" for i in order.items.all())
    total = format_money(order.amount_to_charge, order.currency)
    _send(order, f"Order {order.reference} confirmed - Unique Shop",
          f"Hi {order.full_name},\n\nThank you! Your payment was verified and your order is confirmed.\n\n"
          f"{lines}\n\nTotal paid: {total} {order.currency}\n"
          f"Delivering to: {order.address}, {order.city}, {order.state}\n\n"
          f"Order number: {order.reference}\n- Unique Shop")


def order_shipped(order):
    track = f"\nCourier: {order.courier}\nTracking number: {order.tracking_number}\n" if order.tracking_number else ""
    _send(order, f"Your order {order.reference} is on its way",
          f"Hi {order.full_name},\n\nGood news, your order has shipped.{track}\n- Unique Shop")
