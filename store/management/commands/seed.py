"""Fill the shop with demo products and download their real photos.

Usage:
    python manage.py seed            # create products + download photos
    python manage.py seed            # run again any time to retry missing photos

Photos come from Unsplash (free to use under the Unsplash License). Each photo
is saved into media/ so your site does not depend on Unsplash being online.
Replace any product photo later from the admin (/admin/) with your own.
"""
import html
import re
import time
from decimal import Decimal
from io import BytesIO

import requests
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from store.models import Category, Product

UNSPLASH = "https://unsplash.com/photos/{id}/download?force=true&w=1000"
HEADERS = {"User-Agent": "Mozilla/5.0 (UniqueShop seed script)"}

CATEGORIES = [
    # name, tagline, cover photo id
    ("Clothes", "Dresses, tees, hoodies & jackets", "JfETyx2y9MI"),
    ("Shoes", "Sneakers and everyday kicks", "P2wiVvizD48"),
    ("Perfume", "Signature scents that linger", "L5HKKFLw7j4"),
    ("Jewelry", "Necklaces, pearls & watches", "aldDZePniqg"),
]

# category, name, price (NGN), old price, featured, unsplash photo id, description
PRODUCTS = [
    # ---- Clothes
    ("Clothes", "Crimson Evening Dress", 38500, 45000, True, "JfETyx2y9MI", "A flowing red dress with an elegant fit. Made for dinners, weddings and nights out."),
    ("Clothes", "Blush Floral Slit Dress", 34000, None, True, "KcERAQcCGmw", "Light floral dress with a high slit. Soft fabric that moves beautifully."),
    ("Clothes", "Ivory Summer Dress", 27500, 32000, False, "aJ-CQImupgM", "Clean white dress, easy to style for brunch, church or a garden party."),
    ("Clothes", "Royal Blue Velvet Gown", 62000, 70000, True, "Ie5ooQ2wmek", "Embroidered velvet gown in a deep sky-to-royal blue. A true statement piece."),
    ("Clothes", "Classic White Sleeveless Dress", 24500, None, False, "_c56tTiztfA", "Minimal sleeveless dress with a flattering line."),
    ("Clothes", "Everyday Crew Neck Tee", 8500, 10000, True, "FTrGeAy0RW4", "Soft cotton crew-neck tee in white. Wear it with anything."),
    ("Clothes", "Colour Block Tee Trio", 21000, 25000, False, "4u3_pQklVwc", "Three premium cotton tees in assorted colours."),
    ("Clothes", "Heavy Cotton Black Tee", 9500, None, False, "YChGF6VS8Lc", "Thick, structured black tee that keeps its shape wash after wash."),
    ("Clothes", "Cosy Streetwear Hoodie", 19500, 24000, True, "ImG2A4ou_9A", "Warm fleece-lined hoodie with a relaxed fit."),
    ("Clothes", "Striped Retro Hoodie", 22000, None, False, "_T0KBzDlqzE", "Grey, red and black striped hoodie with a vintage feel."),
    ("Clothes", "Light Wash Denim Jacket", 28000, 33000, True, "h6ajwqvCKsY", "A timeless blue denim jacket that goes over everything."),
    ("Clothes", "Folded Essentials Stack", 26000, None, False, "EpIR9omCGeM", "A stack of soft basics for a capsule wardrobe."),
    # ---- Shoes
    ("Shoes", "Court White Trainers", 32000, 38000, True, "P2wiVvizD48", "Clean white trainers with cushioned soles. All-day comfort."),
    ("Shoes", "Street Runner Low", 29500, None, True, "LvwH3h_KGco", "Lightweight low-top runners with a grippy outsole."),
    ("Shoes", "Retro White Lace-Ups", 27000, 31000, False, "KPydzVyWfqg", "Classic white lace-up sneakers with a vintage profile."),
    ("Shoes", "Heritage Grey Trainers", 35500, None, True, "jKZ8qO6juik", "Premium suede and mesh trainers, built for the long walk."),
    ("Shoes", "Court Pro Basketball Shoes", 41000, 48000, False, "Px3xY9WT0BE", "High-support grey basketball shoes with ankle padding."),
    ("Shoes", "Trail Green Sneakers", 30500, None, False, "HxOlRTqo_F0", "Grey low-top sneakers that handle grass and pavement."),
    ("Shoes", "Midnight Black Slip-Ons", 24000, 28000, False, "OX3WbOF0rpQ", "Sleek black shoes that dress up any outfit."),
    ("Shoes", "Linen White Lifestyle Shoes", 26500, None, False, "1NXsoyQaP5M", "Minimal white shoes, perfect for casual Fridays."),
    ("Shoes", "Tan Leather Sneakers", 33500, 39000, False, "iycXFch44bo", "Brown leather low-tops that age beautifully."),
    # ---- Perfume
    ("Perfume", "Noir Gold Eau de Parfum", 45000, 52000, True, "L5HKKFLw7j4", "Deep, warm and luxurious. Notes of amber, oud and vanilla."),
    ("Perfume", "Crystal Clear Parfum", 38000, None, True, "j1vg92xdoX4", "Fresh, clean and airy. A daytime signature in a crystal bottle."),
    ("Perfume", "Garden Muse Spray", 36500, 42000, False, "DoXaiQ__JEI", "Green floral notes with a hint of musk."),
    ("Perfume", "Gabrielle Rose Essence", 52000, None, True, "dsZVUCti5zg", "Elegant white-floral fragrance with a creamy finish."),
    ("Perfume", "Antique Amber Flacon", 48000, 55000, False, "D1P-vxlB_K0", "Vintage-style glass flacon with sweet amber and spice."),
    ("Perfume", "Golden Ruby Perfume", 41500, None, False, "P7z5i8iBUVE", "Red-gold bottle, bold fruity opening with a sensual base."),
    ("Perfume", "Pure White Mist", 29000, 34000, False, "OG0_nX3RFzw", "A soft, powdery mist for everyday wear."),
    # ---- Jewelry
    ("Jewelry", "Gold Chain Necklace", 28000, 34000, True, "aldDZePniqg", "Polished gold-tone chain necklace with a luxe shine."),
    ("Jewelry", "Pearl Strand Necklace", 31500, None, True, "QMBar9xvhMU", "Timeless pearl necklace for weddings and special days."),
    ("Jewelry", "Heart Pendant Necklace", 18500, 22000, False, "j8K6eiBzG_g", "Dainty gold heart pendant that makes a lovely gift."),
    ("Jewelry", "Silver Pendant Chain", 22500, None, False, "TxCbfMc854c", "Gold and silver pendant on a fine chain."),
    ("Jewelry", "Rose Charm Necklace", 17500, 21000, False, "DXmhzif5izc", "White and silver necklace with delicate charm detail."),
    ("Jewelry", "Chronograph Gold Watch", 85000, 98000, True, "htsyf4VLCP0", "Gold and white analog watch with a refined dial."),
    ("Jewelry", "Gold & Black Chronograph", 92000, None, True, "e-Ga24sP0_s", "Bold gold and black chronograph for the confident wearer."),
    ("Jewelry", "Silver Steel Watch", 74000, 82000, False, "ZdTtm76IuFU", "Slim silver-tone analog watch with a clean face."),
    ("Jewelry", "Classic Leather Strap Watch", 56000, None, False, "uo3_srSCaWM", "Round grey face on a black leather strap."),
    ("Jewelry", "Triple Watch Collection", 120000, 140000, False, "AVSxYIcBxoM", "Three statement watches in a collector's set."),
]


LAST_ERROR = {"msg": ""}
OG_RE = re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', re.I)
OG_RE2 = re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', re.I)


def _get_image(url):
    r = requests.get(url, headers={**HEADERS, "Accept": "image/avif,image/webp,image/*,*/*"},
                     timeout=40, allow_redirects=True)
    if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
        return r.content
    LAST_ERROR["msg"] = f"HTTP {r.status_code} for {url[:80]}"
    return None


def download(photo_id):
    """Return image bytes for an Unsplash photo id, or None."""
    page_headers = {**HEADERS, "Accept": "text/html,application/xhtml+xml"}
    for attempt in range(3):
        try:
            # Method 1: read the photo page, find its real image address (og:image).
            page = requests.get(f"https://unsplash.com/photos/{photo_id}", headers=page_headers, timeout=40)
            m = OG_RE.search(page.text) or OG_RE2.search(page.text) if page.status_code == 200 else None
            if m:
                img_url = html.unescape(m.group(1)).split("?")[0] + "?w=1000&q=80&fm=jpg&fit=crop"
                data = _get_image(img_url)
                if data:
                    return data
            elif page.status_code != 200:
                LAST_ERROR["msg"] = f"photo page HTTP {page.status_code}"
            # Method 2: official download link.
            data = _get_image(UNSPLASH.format(id=photo_id))
            if data:
                return data
        except requests.RequestException as exc:
            LAST_ERROR["msg"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        time.sleep(1.5 * (attempt + 1))
    return None


class Command(BaseCommand):
    help = "Create demo categories/products and download real product photos."

    def add_arguments(self, parser):
        parser.add_argument("--photos", action="store_true",
                            help="Also try to download photos (off by default).")

    def handle(self, *args, **opts):
        get_images = opts["photos"]
        missing = 0

        for name, tagline, photo_id in CATEGORIES:
            cat, _ = Category.objects.get_or_create(name=name, defaults={"tagline": tagline})
            if get_images and not cat.image:
                data = download(photo_id)
                if data:
                    cat.image.save(f"{cat.slug}.jpg", ContentFile(data), save=True)

        for cat_name, name, price, old, featured, photo_id, desc in PRODUCTS:
            cat = Category.objects.get(name=cat_name)
            product, created = Product.objects.get_or_create(
                name=name,
                defaults=dict(category=cat, price=Decimal(price), description=desc,
                              old_price=Decimal(old) if old else None, featured=featured,
                              stock=25),
            )
            if get_images and not product.image:
                data = download(photo_id)
                if data:
                    product.image.save(f"{product.slug}.jpg", ContentFile(data), save=True)
                    self.stdout.write(f"  photo ok   - {name}")
                else:
                    missing += 1
                    self.stdout.write(self.style.WARNING(f"  photo FAIL - {name}  [{LAST_ERROR['msg']}]"))

        self.stdout.write(self.style.SUCCESS(
            f"Done. {Product.objects.count()} products. "
            + ("No photos fetched. Add them in /admin/ > Products." if not get_images else
               f"{missing} photos failed - run 'python manage.py seed' again, or upload them in /admin/."
               if missing else "All photos saved.")))
