from decimal import Decimal

from .models import Product


class Cart:
    """Session-based shopping cart. Key = '<product_id>:<size>'."""

    SESSION_KEY = "cart"

    def __init__(self, request):
        self.session = request.session
        self.data = self.session.setdefault(self.SESSION_KEY, {})

    def _key(self, product_id, size):
        return f"{product_id}:{size or ''}"

    def add(self, product, quantity=1, size=""):
        key = self._key(product.id, size)
        item = self.data.get(key, {"product_id": product.id, "size": size, "qty": 0})
        item["qty"] = min(item["qty"] + quantity, max(product.stock, 1))
        self.data[key] = item
        self.save()

    def set_qty(self, key, quantity):
        if key in self.data:
            if quantity <= 0:
                del self.data[key]
            else:
                self.data[key]["qty"] = quantity
            self.save()

    def remove(self, key):
        self.data.pop(key, None)
        self.save()

    def clear(self):
        self.session[self.SESSION_KEY] = {}
        self.save()

    def save(self):
        self.session.modified = True

    def items(self):
        products = Product.objects.in_bulk([i["product_id"] for i in self.data.values()])
        rows = []
        for key, item in self.data.items():
            product = products.get(item["product_id"])
            if not product or not product.is_active:
                continue
            qty = item["qty"]
            rows.append({
                "key": key,
                "product": product,
                "size": item["size"],
                "qty": qty,
                "line_total": product.price * qty,
            })
        return rows

    def count(self):
        return sum(i["qty"] for i in self.data.values())

    def total(self):
        return sum((r["line_total"] for r in self.items()), Decimal("0"))
