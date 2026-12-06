# Unique Shop

A Django e-commerce site for things people wear: **clothes, shoes, perfume, jewelry**.
White + bright sky-blue theme, 3D animations, real product photos, online payment (Paystack),
and orders that are saved in the database and verified before they show as "placed".

## Run it (5 steps)

```bash
python -m venv venv
venv\Scripts\activate            # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed            # creates 38 products and downloads their real photos
python manage.py createsuperuser # your admin login
python manage.py runserver
```

Open http://127.0.0.1:8000 — admin panel at http://127.0.0.1:8000/admin/

If some photos fail to download (bad internet), just run `python manage.py seed` again;
it only fetches the missing ones. You can replace any photo with your own in the admin.

## How ordering works (confirmed from the database first)

1. Customer fills in checkout. The order is **saved in the database as `pending`** with
   prices taken from the database (never from the browser).
2. Customer is sent to Paystack to pay (card, bank transfer, USSD).
3. Paystack sends them back; the server **asks Paystack to verify** the payment and checks
   the amount matches the order total.
4. Only then the database row becomes `paid`, stock is reduced, and the
   "Order confirmed" page opens. That page reads the status **from the database** — if the
   order isn't confirmed there, the customer is shown "Your order is not placed yet" instead.

## Turn on real payments

1. Create a free account at https://paystack.com and copy your **secret key**
   (use the `sk_test_...` key first to test with test cards).
2. Set it before running the server:

```bash
set PAYSTACK_SECRET_KEY=sk_test_xxxxxxxx        # Windows
export PAYSTACK_SECRET_KEY=sk_test_xxxxxxxx     # Mac/Linux
set SITE_URL=http://127.0.0.1:8000              # your real domain when live
```

Without a key, the site shows a clearly-labelled **demo payment page** (development only,
disabled when DEBUG is off or a key is set) so you can try the full flow.

## Going live checklist

- `DJANGO_DEBUG=0`, a long random `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS=yourdomain.com`
- Use HTTPS, switch the database to PostgreSQL, and serve media files with your web server
- Use your live Paystack key and set `SITE_URL` to your domain
- Optional hardening: add a Paystack webhook so orders confirm even if a customer closes the tab

## Tests

`python manage.py test` checks the order flow (pending vs confirmed, wrong payment amounts rejected, etc.).

## Photo credit

Product photos come from Unsplash and are free to use under the Unsplash License.
