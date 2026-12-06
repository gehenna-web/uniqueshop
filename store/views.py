import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .cart import Cart
from .forms import CheckoutForm, SignUpForm
from .models import Category, Order, OrderItem, Product

PAYSTACK_BASE = "https://api.paystack.co"
SIZES = ["XS", "S", "M", "L", "XL", "XXL"]


# ---------------------------------------------------------------- catalogue
def home(request):
    with_photos = Product.objects.filter(is_active=True).exclude(image="")
    ring = list(with_photos.filter(featured=True)[:6]) or list(Product.objects.filter(is_active=True)[:6])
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


# --------------------------------------------------------------------- cart
@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    qty = max(1, int(request.POST.get("qty", 1) or 1))
    Cart(request).add(product, qty, request.POST.get("size", ""))
    messages.success(request, f"{product.name} added to your bag.")
    return redirect(request.POST.get("next") or "cart")


def cart_view(request):
    cart = Cart(request)
    return render(request, "store/cart.html", {"items": cart.items(), "total": cart.total()})


@require_POST
def cart_update(request, key):
    Cart(request).set_qty(key, int(request.POST.get("qty", 1) or 0))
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


def checkout(request):
    cart = Cart(request)
    items = cart.items()
    if not items:
        messages.info(request, "Your bag is empty.")
        return redirect("product_list")

    initial = {}
    if request.user.is_authenticated:
        initial = {"full_name": request.user.get_full_name(), "email": request.user.email}
    form = CheckoutForm(request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        # Re-check stock on the server, never trust the browser.
        for row in items:
            if row["qty"] > row["product"].stock:
                messages.error(request, f"Sorry, only {row['product'].stock} of {row['product'].name} left.")
                return redirect("cart")
        with transaction.atomic():
            order = form.save(commit=False)
            order.user = request.user if request.user.is_authenticated else None
            order.total = cart.total()
            order.status = Order.PENDING
            order.save()  # <- the order now exists in the DATABASE (pending)
            OrderItem.objects.bulk_create([
                OrderItem(order=order, product=r["product"], product_name=r["product"].name,
                          price=r["product"].price, quantity=r["qty"], size=r["size"])
                for r in items
            ])
        _remember_order(request, order)
        return redirect("pay", reference=order.reference)

    return render(request, "store/checkout.html", {"form": form, "items": items, "total": cart.total()})


# ------------------------------------------------------------------ payment
def pay(request, reference):
    """Start online payment for an order that is already saved in the database."""
    order = _get_my_order(request, reference)
    if order.is_confirmed:
        return redirect("order_confirmed", reference=order.reference)

    if settings.PAYSTACK_SECRET_KEY:
        try:
            resp = requests.post(
                f"{PAYSTACK_BASE}/transaction/initialize",
                headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"},
                json={
                    "email": order.email,
                    "amount": int(order.total * 100),  # kobo
                    "reference": order.reference,
                    "currency": "NGN",
                    "callback_url": f"{settings.SITE_URL}/pay/verify/{order.reference}/",
                },
                timeout=20,
            )
            data = resp.json()
        except (requests.RequestException, ValueError):
            messages.error(request, "Could not reach the payment provider. Please try again.")
            return redirect("order_pending", reference=order.reference)
        if data.get("status"):
            return redirect(data["data"]["authorization_url"])
        messages.error(request, "Payment could not be started. Please try again.")
        return redirect("order_pending", reference=order.reference)

    # No Paystack key configured -> clearly-labelled demo gateway (development only).
    return render(request, "store/demo_gateway.html", {"order": order})


def _mark_paid(order):
    """Atomically flip an order to PAID and deduct stock (idempotent)."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status in Order.CONFIRMED_STATES:
            return order
        order.status = Order.PAID
        order.paid_at = timezone.now()
        order.save(update_fields=["status", "paid_at"])
        for item in order.items.select_related("product"):
            if item.product:
                p = Product.objects.select_for_update().get(pk=item.product_id)
                p.stock = max(p.stock - item.quantity, 0)
                p.save(update_fields=["stock"])
    return order


def verify_payment(request, reference):
    """Paystack redirects the customer here. We confirm with Paystack AND the database."""
    order = _get_my_order(request, reference)
    if order.is_confirmed:
        return redirect("order_confirmed", reference=order.reference)

    verified = False
    if settings.PAYSTACK_SECRET_KEY:
        try:
            resp = requests.get(
                f"{PAYSTACK_BASE}/transaction/verify/{order.reference}",
                headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"},
                timeout=20,
            )
            data = resp.json().get("data", {})
            verified = (data.get("status") == "success"
                        and int(data.get("amount", 0)) == int(order.total * 100))
        except (requests.RequestException, ValueError):
            verified = False

    if verified:
        _mark_paid(order)
        return redirect("order_confirmed", reference=order.reference)

    order.status = Order.FAILED
    order.save(update_fields=["status"])
    messages.error(request, "We could not confirm your payment.")
    return redirect("order_pending", reference=order.reference)


@require_POST
def demo_pay(request, reference):
    """DEVELOPMENT ONLY: simulates a successful payment when no Paystack key is set."""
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
    if order.status == Order.FAILED:
        order.status = Order.PENDING   # allow another attempt
        order.save(update_fields=["status"])
        was_failed = True
    else:
        was_failed = False
    return render(request, "store/order_pending.html", {"order": order, "was_failed": was_failed})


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
