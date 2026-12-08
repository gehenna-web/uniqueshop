import hashlib
import hmac
import json
import logging
import re
from decimal import Decimal

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import notifications
from .cart import Cart
from .countries import COUNTRY_NAMES
from .currency import (CURRENCIES, charge_currency, convert, detect_country, format_money,
                       get_currency, quantize, rate_from_ngn)
from .forms import CheckoutForm, SignUpForm
from .models import Category, Order, OrderItem, Product
from .shipping import find_zone, shipping_for

log = logging.getLogger(__name__)
PAYSTACK_BASE = "https://api.paystack.co"
SIZES = ["XS", "S", "M", "L", "XL", "XXL"]


def _int(value, default=1):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_next(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    ok = url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                         require_https=request.is_secure())
    return nxt if ok else fallback


# ---------------------------------------------------------------- catalogue
def home(request):
    with_photos = Product.objects.filter(is_active=True).exclude(image="")
    ring = list(with_photos.filter(featured=True)[:8]) or list(Product.objects.filter(is_active=True)[:8])
    return render(request, "store/home.html", {
        "ring": ring,
        "featured": Product.objects.filter(is_active=True, featured=True)[:8],
        "newest": Product.objects.filter(is_active=True)[:8],
        "categories": Category.objects.all(),
    })


def product_list(request, slug=None):
    products = Product.objects.filter(is_active=True).select_related("category")
    category = None
    if slug:
        category = get_object_or_404(Category, slug=slug)
        products = products.filter(category=category)
    q = request.GET.get("q", "").strip()
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q))
    sort = request.GET.get("sort", "new")
    products = products.order_by({"low": "price", "high": "-price"}.get(sort, "-created"))
    return render(request, "store/product_list.html",
                  {"products": products, "category": category, "q": q, "sort": sort})


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    related = Product.objects.filter(category=product.category, is_active=True).exclude(pk=product.pk)[:4]
    wearable_sizes = SIZES if product.category.slug in ("clothes", "clothing") else []
    return render(request, "store/product_detail.html",
                  {"product": product, "related": related, "sizes": wearable_sizes})


# ---------------------------------------------------------------- currency
@require_POST
def set_currency(request):
    code = request.POST.get("code", "")
    if code in CURRENCIES:
        request.session["currency"] = code
    return redirect(_safe_next(request, "home"))


# --------------------------------------------------------------------- cart
@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    qty = max(1, _int(request.POST.get("qty"), 1))
    Cart(request).add(product, qty, request.POST.get("size", ""))
    messages.success(request, f"{product.name} added to your bag.")
    return redirect(_safe_next(request, "cart"))


def cart_view(request):
    cart = Cart(request)
    return render(request, "store/cart.html", {"items": cart.items(), "total": cart.total()})


@require_POST
def cart_update(request, key):
    Cart(request).set_qty(key, _int(request.POST.get("qty"), 1))
    return redirect("cart")


@require_POST
def cart_remove(request, key):
    Cart(request).remove(key)
    return redirect("cart")


# ----------------------------------------------------------------- checkout
def _remember_order(request, order):
    refs = request.session.setdefault("my_orders", [])
    if order.reference not in refs:
        refs.append(order.reference)
        request.session.modified = True


def _get_my_order(request, reference):
    order = get_object_or_404(Order, reference=reference)
    mine = order.reference in request.session.get("my_orders", []) or (
        request.user.is_authenticated and order.user_id == request.user.id)
    if not mine:
        raise Http404
    return order


def _charge_amount(total_ngn, code):
    """Naira total -> amount in the charge currency, to 2 decimals."""
    if code == "NGN":
        return quantize(total_ngn)
    return quantize(Decimal(total_ngn) * rate_from_ngn(code))


def build_quote(request, country, cart_total):
    """Delivery fee, grand total and charge note for a country, as display text."""
    fee, zone = shipping_for(country, cart_total)
    total = Decimal(cart_total) + fee
    shown = get_currency(request)
    charged_in = charge_currency(shown)
    note = ""
    if charged_in != shown:
        note = f"You will be charged {format_money(_charge_amount(total, charged_in), charged_in)} {charged_in}."
    return {
        "fee": fee, "total": total, "zone": zone,
        "fee_text": "Free" if fee == 0 else format_money(convert(fee, shown), shown),
        "total_text": format_money(convert(total, shown), shown),
        "eta": f"Delivery in {zone.eta}" if zone else "",
        "charge_note": note,
    }


@require_GET
def checkout_quote(request):
    country = request.GET.get("country", "NG").upper()
    q = build_quote(request, country, Cart(request).total())
    return JsonResponse({k: q[k] for k in ("fee_text", "total_text", "eta", "charge_note")})


def checkout(request):
    cart = Cart(request)
    items = cart.items()
    if not items:
        messages.info(request, "Your bag is empty.")
        return redirect("product_list")

    detected = detect_country(request)
    initial = {"country": detected if detected in COUNTRY_NAMES else "NG"}
    if request.user.is_authenticated:
        initial.update({"full_name": request.user.get_full_name(), "email": request.user.email})
    form = CheckoutForm(request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        # Re-check stock on the server, never trust the browser.
        for row in items:
            if row["qty"] > row["product"].stock:
                messages.error(request, f"Sorry, only {row['product'].stock} of {row['product'].name} left.")
                return redirect("cart")
        subtotal = cart.total()
        fee, _zone = shipping_for(form.cleaned_data["country"], subtotal)
        code = charge_currency(get_currency(request))
        rate = Decimal("1") if code == "NGN" else rate_from_ngn(code)
        total = subtotal + fee
        with transaction.atomic():
            order = form.save(commit=False)
            order.user = request.user if request.user.is_authenticated else None
            order.shipping_fee = fee
            order.total = total
            order.currency = code
            order.exchange_rate = rate
            order.charge_total = _charge_amount(total, code)
            order.status = Order.PENDING
            order.save()  # <- the order now exists in the DATABASE (pending)
            OrderItem.objects.bulk_create([
                OrderItem(order=order, product=r["product"], product_name=r["product"].name,
                          price=r["product"].price, quantity=r["qty"], size=r["size"])
                for r in items
            ])
        _remember_order(request, order)
        return redirect("pay", reference=order.reference)

    country = form["country"].value() or initial["country"]
    quote = build_quote(request, country, cart.total())
    return render(request, "store/checkout.html",
                  {"form": form, "items": items, "total": cart.total(), "quote": quote})


# ------------------------------------------------------------------ payment
def pay(request, reference):
    """Start online payment for an order that is already saved in the database."""
    order = _get_my_order(request, reference)
    if order.is_confirmed:
        return redirect("order_confirmed", reference=order.reference)

    if settings.PAYSTACK_SECRET_KEY:
        # A fresh reference per attempt: Paystack refuses to reuse one.
        order.attempts += 1
        order.paystack_ref = f"{order.reference}-{order.attempts}"
        order.save(update_fields=["attempts", "paystack_ref"])
        try:
            resp = requests.post(
                f"{PAYSTACK_BASE}/transaction/initialize",
                headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"},
                json={
                    "email": order.email,
                    "amount": order.amount_minor,
                    "currency": order.currency,
                    "reference": order.paystack_ref,
                    "callback_url": f"{settings.SITE_URL}/pay/verify/{order.reference}/",
                    "metadata": {"order": order.reference, "customer": order.full_name},
                },
                timeout=20,
            )
            data = resp.json()
        except (requests.RequestException, ValueError):
            messages.error(request, "Could not reach the payment provider. Please try again.")
            return redirect("order_pending", reference=order.reference)
        if data.get("status"):
            return redirect(data["data"]["authorization_url"])
        log.error("Paystack initialize failed for %s: %s", order.reference, data.get("message"))
        hint = f" ({data.get('message')})" if settings.DEBUG else ""
        messages.error(request, f"Payment could not be started. Please try again.{hint}")
        return redirect("order_pending", reference=order.reference)

    # No Paystack key configured -> clearly-labelled demo gateway (development only).
    return render(request, "store/demo_gateway.html", {"order": order})


def _mark_paid(order):
    """Atomically flip an order to PAID and deduct stock. Safe to call twice."""
    changed = False
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status not in Order.CONFIRMED_STATES:
            order.status = Order.PAID
            order.paid_at = timezone.now()
            order.save(update_fields=["status", "paid_at"])
            for item in order.items.select_related("product"):
                if item.product:
                    p = Product.objects.select_for_update().get(pk=item.product_id)
                    p.stock = max(p.stock - item.quantity, 0)
                    p.save(update_fields=["stock"])
            changed = True
    if changed:
        notifications.order_confirmed(order)
    return order


def _payment_matches(order, data):
    """Paystack's record must be a success, in the right currency, for the right amount."""
    return (data.get("status") == "success"
            and data.get("currency", order.currency) == order.currency
            and int(data.get("amount", 0)) == order.amount_minor)


def verify_payment(request, reference):
    """Paystack redirects the customer here. We confirm with Paystack AND the database."""
    order = _get_my_order(request, reference)
    if order.is_confirmed:
        return redirect("order_confirmed", reference=order.reference)

    verified = False
    if settings.PAYSTACK_SECRET_KEY:
        try:
            resp = requests.get(
                f"{PAYSTACK_BASE}/transaction/verify/{order.paystack_ref or order.reference}",
                headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"},
                timeout=20,
            )
            verified = _payment_matches(order, resp.json().get("data", {}))
        except (requests.RequestException, ValueError):
            verified = False

    if verified:
        _mark_paid(order)
        return redirect("order_confirmed", reference=order.reference)

    order.status = Order.FAILED
    order.save(update_fields=["status"])
    messages.error(request, "We could not confirm your payment.")
    return redirect("order_pending", reference=order.reference)


@csrf_exempt
@require_POST
def paystack_webhook(request):
    """Paystack calls this server-to-server, so orders confirm even if the customer
    closes the tab after paying. Every call is signature-checked."""
    secret = settings.PAYSTACK_SECRET_KEY
    if not secret:
        return HttpResponse(status=404)
    expected = hmac.new(secret.encode(), request.body, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(request.headers.get("X-Paystack-Signature", ""), expected):
        return HttpResponse(status=401)
    try:
        event = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)

    if event.get("event") == "charge.success":
        data = event.get("data") or {}
        ref = data.get("reference", "")
        order = (Order.objects.filter(reference=ref).first()
                 or Order.objects.filter(reference=re.sub(r"-\d+$", "", ref)).first())
        if order and _payment_matches(order, data):
            _mark_paid(order)
    return HttpResponse(status=200)


@require_POST
def demo_pay(request, reference):
    """DEVELOPMENT ONLY: simulates a payment when no Paystack key is set."""
    if settings.PAYSTACK_SECRET_KEY or not settings.DEBUG:
        raise Http404
    order = _get_my_order(request, reference)
    if request.POST.get("result") == "success":
        _mark_paid(order)
        return redirect("order_confirmed", reference=order.reference)
    order.status = Order.FAILED
    order.save(update_fields=["status"])
    return redirect("order_pending", reference=order.reference)


def order_confirmed(request, reference):
    """Only shows 'order placed' when the DATABASE says the order is confirmed."""
    order = _get_my_order(request, reference)
    order.refresh_from_db()
    if not order.is_confirmed:
        return redirect("order_pending", reference=order.reference)
    Cart(request).clear()
    return render(request, "store/order_confirmed.html", {"order": order})


def order_pending(request, reference):
    order = _get_my_order(request, reference)
    if order.is_confirmed:
        return redirect("order_confirmed", reference=order.reference)
    was_failed = order.status == Order.FAILED
    if was_failed:
        order.status = Order.PENDING   # allow another attempt
        order.save(update_fields=["status"])
    return render(request, "store/order_pending.html", {"order": order, "was_failed": was_failed})


# ----------------------------------------------------------------- tracking
def _timeline(order):
    reached = {Order.PENDING: 0, Order.FAILED: 0, Order.CANCELLED: 0,
               Order.PAID: 1, Order.SHIPPED: 2, Order.DELIVERED: 3}[order.status]
    labels = ["Order placed", "Payment confirmed", "Shipped", "Delivered"]
    return [{"label": label, "done": i <= reached, "current": i == reached}
            for i, label in enumerate(labels)]


def _track_context(order):
    zone = find_zone(order.country)
    return {"order": order, "steps": _timeline(order),
            "country_name": COUNTRY_NAMES.get(order.country, order.country),
            "eta": zone.eta if zone else ""}


def order_status(request, reference):
    order = _get_my_order(request, reference)
    return render(request, "store/track.html", _track_context(order))


def track_order(request):
    """Look up an order with its number + the email used at checkout."""
    ref = request.GET.get("ref", "").strip()
    email = request.GET.get("email", "").strip()
    ctx = {"ref": ref, "email": email, "error": ""}
    if ref or email:
        order = Order.objects.filter(reference__iexact=ref, email__iexact=email).first()
        if order:
            ctx.update(_track_context(order))
        else:
            ctx["error"] = "We could not find an order with that number and email."
    return render(request, "store/track.html", ctx)


# ------------------------------------------------------------------ account
def signup(request):
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("home")
    return render(request, "store/signup.html", {"form": form})


@login_required
def my_orders(request):
    return render(request, "store/my_orders.html",
                  {"orders": request.user.orders.prefetch_related("items")})
