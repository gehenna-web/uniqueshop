from decimal import Decimal

from django.db import migrations

AFRICA = ("DZ,AO,BJ,BW,BF,BI,CM,CV,CF,TD,KM,CG,CD,CI,DJ,EG,GQ,ER,SZ,ET,GA,GM,GH,GN,GW,KE,LS,LR,LY,"
          "MG,MW,ML,MR,MU,MA,MZ,NA,NE,RW,ST,SN,SC,SL,SO,ZA,SS,SD,TZ,TG,TN,UG,ZM,ZW")


def create_zones(apps, schema_editor):
    Zone = apps.get_model("store", "ShippingZone")
    if Zone.objects.exists():
        return
    # SAMPLE RATES - change them in the admin under Shipping zones.
    Zone.objects.create(name="Nigeria", countries="NG", fee=Decimal("3500"),
                        free_over=Decimal("150000"), min_days=2, max_days=5)
    Zone.objects.create(name="Rest of Africa", countries=AFRICA, fee=Decimal("25000"),
                        min_days=5, max_days=10)
    Zone.objects.create(name="Rest of the world", countries="*", fee=Decimal("45000"),
                        min_days=7, max_days=14)


class Migration(migrations.Migration):
    dependencies = [("store", "0002_shipping_currency_tracking")]
    operations = [migrations.RunPython(create_zones, migrations.RunPython.noop)]
