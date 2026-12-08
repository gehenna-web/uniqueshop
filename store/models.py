import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(unique=True, blank=True)
    tagline = models.CharField(max_length=120, blank=True)
    image = models.ImageField(upload_to="categories/", blank=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.CASCADE)
    name = models.CharField(max_length=140)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    old_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    image = models.ImageField(upload_to="products/", blank=True)
    stock = models.PositiveIntegerField(default=20)
    featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)
            slug, n = base, 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                n += 1
                slug = f"{base}-{n}"
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("product_detail", args=[self.slug])

    @property
    def discount_percent(self):
        if self.old_price and self.old_price > self.price:
            return int((1 - self.price / self.old_price) * 100)
        return 0

    def __str__(self):
        return self.name


class Order(models.Model):
    PENDING = "pending"        # saved in database, waiting for payment
    PAID = "paid"              # payment verified with Paystack
    FAILED = "failed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (PENDING, "Pending payment"),
        (PAID, "Paid - confirmed"),
        (FAILED, "Payment failed"),
        (SHIPPED, "Shipped"),
        (DELIVERED, "Delivered"),
        (CANCELLED, "Cancelled"),
    ]
    CONFIRMED_STATES = (PAID, SHIPPED, DELIVERED)

    reference = models.CharField(max_length=40, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="orders")
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=80)
    country = models.CharField(max_length=2, default="NG")
    # `total` and `shipping_fee` are always in naira (the shop's base currency).
    shipping_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    # What the customer is actually charged (NGN, or USD for customers abroad).
    currency = models.CharField(max_length=3, default="NGN")
    exchange_rate = models.DecimalField(max_digits=22, decimal_places=12, default=Decimal("1"))
    charge_total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    paystack_ref = models.CharField(max_length=60, blank=True, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=PENDING)
    courier = models.CharField(max_length=80, blank=True)
    tracking_number = models.CharField(max_length=80, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = "US-" + uuid.uuid4().hex[:12].upper()
        super().save(*args, **kwargs)

    @property
    def is_confirmed(self):
        return self.status in self.CONFIRMED_STATES

    @property
    def amount_to_charge(self):
        """Amount in the charge currency (older orders only have the naira total)."""
        return self.charge_total if self.charge_total > 0 else self.total

    @property
    def amount_minor(self):
        """Amount in kobo / cents, as Paystack expects."""
        return int((self.amount_to_charge * 100).to_integral_value())

    @property
    def subtotal(self):
        return self.total - self.shipping_fee

    def __str__(self):
        return f"{self.reference} ({self.get_status_display()})"


class ShippingZone(models.Model):
    """Delivery price and time for a set of countries. Edit these in the admin."""
    name = models.CharField(max_length=80)
    countries = models.CharField(
        max_length=900,
        help_text="Comma-separated 2-letter country codes, e.g. NG or GH,KE,ZA. "
                  "Use * for 'everywhere else'.")
    fee = models.DecimalField("Delivery fee (NGN)", max_digits=12, decimal_places=2)
    free_over = models.DecimalField("Free delivery over (NGN)", max_digits=12, decimal_places=2,
                                    null=True, blank=True)
    min_days = models.PositiveSmallIntegerField(default=2)
    max_days = models.PositiveSmallIntegerField(default=5)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    @property
    def country_list(self):
        return [c.strip().upper() for c in self.countries.split(",") if c.strip()]

    @property
    def eta(self):
        return f"{self.min_days}-{self.max_days} working days"

    def __str__(self):
        return self.name


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, null=True, on_delete=models.SET_NULL)
    product_name = models.CharField(max_length=140)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    size = models.CharField(max_length=20, blank=True)

    @property
    def line_total(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"
