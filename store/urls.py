from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("shop/", views.product_list, name="product_list"),
    path("shop/category/<slug:slug>/", views.product_list, name="category"),
    path("product/<slug:slug>/", views.product_detail, name="product_detail"),

    path("currency/", views.set_currency, name="set_currency"),

    path("bag/", views.cart_view, name="cart"),
    path("bag/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("bag/update/<path:key>/", views.cart_update, name="cart_update"),
    path("bag/remove/<path:key>/", views.cart_remove, name="cart_remove"),

    path("checkout/", views.checkout, name="checkout"),
    path("checkout/quote/", views.checkout_quote, name="checkout_quote"),
    # webhook must come before the generic pay/<reference>/ route
    path("pay/webhook/", views.paystack_webhook, name="paystack_webhook"),
    path("pay/<str:reference>/", views.pay, name="pay"),
    path("pay/verify/<str:reference>/", views.verify_payment, name="verify_payment"),
    path("pay/demo/<str:reference>/", views.demo_pay, name="demo_pay"),
    path("order/<str:reference>/confirmed/", views.order_confirmed, name="order_confirmed"),
    path("order/<str:reference>/pending/", views.order_pending, name="order_pending"),
    path("order/<str:reference>/track/", views.order_status, name="order_status"),
    path("track/", views.track_order, name="track_order"),

    path("account/orders/", views.my_orders, name="my_orders"),
    path("account/signup/", views.signup, name="signup"),
    path("account/login/", auth_views.LoginView.as_view(template_name="store/login.html"), name="login"),
    path("account/logout/", auth_views.LogoutView.as_view(), name="logout"),
]
