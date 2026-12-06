import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "unique_shop.settings")
django.setup()

from django.conf import settings
from django.db import connection
from store.models import Product

host = str(connection.settings_dict.get("HOST") or "")
print("Database type:", connection.vendor)
print("Is Neon:", "neon" in host)
print("Products total:", Product.objects.count())
print("Products with an image value:", Product.objects.exclude(image="").exclude(image__isnull=True).count())
print("MEDIA_ROOT:", settings.MEDIA_ROOT)

print("--- first 5 products ---")
for p in Product.objects.all()[:5]:
    print(p.pk, str(p), repr(p.image.name))

print("--- files in media folder ---")
count = 0
for root, dirs, files in os.walk(settings.MEDIA_ROOT):
    for f in files:
        count += 1
        if count <= 8:
            print(os.path.join(root, f))
print("Total files in media:", count)