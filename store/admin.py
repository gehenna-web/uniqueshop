from django.contrib import admin

from . import notifications
from .models import Category, Order, OrderItem, Product, ShippingZone


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "tagline")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "stock", "featured", "is_active")
    list_filter = ("category", "featured", "is_active")
    search_fields = ("name",)
    list_editable = ("price", "stock", "featured", "is_active")


@admin.register(ShippingZone)
class ShippingZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "countries", "fee", "free_over", "min_days", "max_days", "is_active")
    list_editable = ("fee", "free_over", "min_days", "max_days", "is_active")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "product_name", "price", "quantity", "size")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "full_name", "country", "total", "currency", "charge_total",
                    "status", "tracking_number", "created")
    list_filter = ("status", "currency", "country", "created")
    search_fields = ("reference", "full_name", "email", "phone", "tracking_number")
    readonly_fields = ("reference", "total", "shipping_fee", "currency", "exchange_rate",
                       "charge_total", "paystack_ref", "attempts", "created", "paid_at")
    inlines = [OrderItemInline]
    actions = ["mark_shipped", "mark_delivered"]

    def save_model(self, request, obj, form, change):
        was_shipped = False
        if change:
            was_shipped = Order.objects.filter(pk=obj.pk, status=Order.SHIPPED).exists()
        super().save_model(request, obj, form, change)
        if obj.status == Order.SHIPPED and not was_shipped:
            notifications.order_shipped(obj)

    @admin.action(description="Mark selected paid orders as shipped (emails the customer)")
    def mark_shipped(self, request, queryset):
        for order in queryset.filter(status=Order.PAID):
            order.status = Order.SHIPPED
            order.save(update_fields=["status"])
            notifications.order_shipped(order)

    @admin.action(description="Mark selected shipped orders as delivered")
    def mark_delivered(self, request, queryset):
        queryset.filter(status=Order.SHIPPED).update(status=Order.DELIVERED)
