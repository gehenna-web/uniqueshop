from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, Order, Product


@override_settings(PAYSTACK_SECRET_KEY="", DEBUG=True)
class OrderFlowTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Shoes")
        self.p = Product.objects.create(category=cat, name="Test Sneaker", price=Decimal("10000"), stock=5, featured=True)

    def _checkout(self):
        self.client.post(reverse("cart_add", args=[self.p.id]), {"qty": 2})
        resp = self.client.post(reverse("checkout"), {
            "full_name": "Ada N", "email": "ada@example.com", "phone": "08030000000",
            "address": "1 Test Street", "city": "Lagos", "state": "Lagos"})
        return Order.objects.get()

    def test_pages_load(self):
        for url in [reverse("home"), reverse("product_list"), reverse("category", args=["shoes"]),
                    self.p.get_absolute_url(), reverse("cart"), reverse("login"), reverse("signup")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_order_saved_pending_and_not_shown_as_placed(self):
        order = self._checkout()
        self.assertEqual(order.status, Order.PENDING)
        self.assertEqual(order.total, Decimal("20000"))
        # Confirmation page must bounce to "not placed yet" while DB says pending
        resp = self.client.get(reverse("order_confirmed", args=[order.reference]))
        self.assertRedirects(resp, reverse("order_pending", args=[order.reference]))

    def test_paid_order_is_confirmed_and_stock_drops(self):
        order = self._checkout()
        self.client.post(reverse("demo_pay", args=[order.reference]), {"result": "success"})
        order.refresh_from_db(); self.p.refresh_from_db()
        self.assertEqual(order.status, Order.PAID)
        self.assertEqual(self.p.stock, 3)
        self.assertEqual(self.client.get(reverse("order_confirmed", args=[order.reference])).status_code, 200)

    def test_failed_payment_not_confirmed(self):
        order = self._checkout()
        self.client.post(reverse("demo_pay", args=[order.reference]), {"result": "fail"})
        order.refresh_from_db()
        self.assertFalse(order.is_confirmed)

    def test_other_visitor_cannot_see_order(self):
        order = self._checkout()
        self.client.logout(); self.client.cookies.clear()
        self.assertEqual(self.client.get(reverse("order_confirmed", args=[order.reference])).status_code, 404)

    @override_settings(PAYSTACK_SECRET_KEY="sk_test_x")
    def test_verify_without_real_payment_does_not_confirm(self):
        order = self._checkout()
        from unittest import mock
        with mock.patch("store.views.requests.get") as g:
            g.return_value.json.return_value = {"data": {"status": "abandoned", "amount": 0}}
            self.client.get(reverse("verify_payment", args=[order.reference]))
        order.refresh_from_db()
        self.assertFalse(order.is_confirmed)

    @override_settings(PAYSTACK_SECRET_KEY="sk_test_x")
    def test_verify_wrong_amount_rejected_and_right_amount_accepted(self):
        order = self._checkout()
        from unittest import mock
        with mock.patch("store.views.requests.get") as g:
            g.return_value.json.return_value = {"data": {"status": "success", "amount": 100}}
            self.client.get(reverse("verify_payment", args=[order.reference]))
            order.refresh_from_db(); self.assertFalse(order.is_confirmed)
            g.return_value.json.return_value = {"data": {"status": "success", "amount": 2000000}}
            self.client.get(reverse("verify_payment", args=[order.reference]))
            order.refresh_from_db(); self.assertTrue(order.is_confirmed)
