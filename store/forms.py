from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .countries import COUNTRIES
from .models import Order


class CheckoutForm(forms.ModelForm):
    country = forms.ChoiceField(choices=COUNTRIES, initial="NG")

    class Meta:
        model = Order
        fields = ["full_name", "email", "phone", "address", "city", "state", "country"]
        widgets = {
            "full_name": forms.TextInput(attrs={"placeholder": "Full name", "autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"placeholder": "Email (receipt is sent here)"}),
            "phone": forms.TextInput(attrs={"placeholder": "Phone, with country code e.g. +234 803 000 0000"}),
            "address": forms.TextInput(attrs={"placeholder": "Delivery address"}),
            "city": forms.TextInput(attrs={"placeholder": "City"}),
            "state": forms.TextInput(attrs={"placeholder": "State / Region"}),
        }


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")
