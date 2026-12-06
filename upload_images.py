import os
import sqlite3
from pathlib import Path

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "unique_shop.settings")
django.setup()

from django.conf import settings
from django.core.files import File

from store.models import Product

LOCAL_DB = Path(settings.BASE_DIR) / "db.sqlite3"
if not LOCAL_DB.exists():
    raise SystemExit(f"Local database not found at: {LOCAL_DB}")

con = sqlite3.connect(LOCAL_DB)
cur = con.cursor()
cols = [r[1] for r in cur.execute("PRAGMA table_info(store_product)")]
name_col = "name" if "name" in cols else "title"
rows = cur.execute(
    f"SELECT {name_col}, image FROM store_product "
    "WHERE image IS NOT NULL AND image != ''"
).fetchall()
con.close()

local_images = {n.strip().lower(): img for n, img in rows}
print("Local products with a photo:", len(local_images))

done = no_match = no_file = 0
for p in Product.objects.filter(image=""):
    key = str(getattr(p, name_col)).strip().lower()
    rel = local_images.get(key)
    if not rel:
        no_match += 1
        print("no local photo for:", p.pk, key)
        continue
    path = Path(settings.MEDIA_ROOT) / rel
    if not path.exists():
        no_file += 1
        print("file not found:", rel)
        continue
    short_name = f"p{p.pk}{path.suffix.lower()}"
    with open(path, "rb") as f:
        p.image.save(short_name, File(f), save=True)
    done += 1
    print("uploaded:", p.pk, short_name)

print(f"Finished. Uploaded {done}, no match {no_match}, file missing {no_file}.")