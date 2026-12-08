from decimal import Decimal

from django import template

from ..currency import convert, format_money

register = template.Library()


@register.simple_tag(takes_context=True)
def money(context, amount_ngn):
    """Show a naira amount in the visitor's currency."""
    code = context.get("currency", "NGN")
    return format_money(convert(Decimal(amount_ngn), code), code)


@register.simple_tag
def order_money(order, amount_ngn):
    """Show a naira amount in the currency an order was charged in."""
    return format_money(Decimal(amount_ngn) * order.exchange_rate, order.currency)


@register.simple_tag
def charged(order):
    """The exact amount an order was (or will be) charged."""
    return f"{format_money(order.amount_to_charge, order.currency)} {order.currency}"
