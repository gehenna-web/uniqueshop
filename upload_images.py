import os
from pathlib import Path

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "unique_shop.settings")
django.setup()

from django.conf import settings
from django.core.files import File

from store.models import Product

done, missing = 0, 0
for p in Product.objects.exclude(image="").exclude(image__isnull=True):
    local = Path(settings.MEDIA_ROOT) / p.image.name
    if local.exists():
        with open(local, "rb") as f:
            p.image.save(local.name, File(f), save=True)
        done += 1
        print("uploaded:", p.pk)
    else:
        missing += 1
        print("file not found for product:", p.pk, p.image.name)

print(f"Finished. Uploaded {done}, missing {missing}.")