from django.contrib import admin

from .models import Category, Order, OrderItem, Product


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


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "product_name", "price", "quantity", "size")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "full_name", "total", "status", "created", "paid_at")
    list_filter = ("status", "created")
    search_fields = ("reference", "full_name", "email", "phone")
    readonly_fields = ("reference", "total", "created", "paid_at")
    inlines = [OrderItemInline]
