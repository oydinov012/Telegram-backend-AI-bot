"""Mavjud yozuvlarning qidiruv skeletlarini to'ldiradi (0006 va catalog 0002 da qo'shilgan ustunlar)."""

from django.db import migrations

from catalog.translit import skelet

USTUNLAR = [
    ("catalog", "Category", {"name": "search_name"}),
    ("invoices", "Supplier", {"name": "search_name"}),
    ("invoices", "Invoice", {"invoice_number": "search_number"}),
    ("invoices", "InvoiceItem", {"raw_name": "search_name", "category_suggestion": "search_category"}),
]


def toldir(apps, schema_editor):
    for ilova, model_nomi, juftlar in USTUNLAR:
        model = apps.get_model(ilova, model_nomi)
        yozuvlar = list(model.objects.only("pk", *juftlar))
        for obj in yozuvlar:
            for manba, maqsad in juftlar.items():
                setattr(obj, maqsad, skelet(getattr(obj, manba) or ""))
        model.objects.bulk_update(yozuvlar, list(juftlar.values()), batch_size=500)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0002_qidiruv_skeleti"),
        ("invoices", "0006_qidiruv_skeleti"),
    ]

    operations = [migrations.RunPython(toldir, migrations.RunPython.noop)]
