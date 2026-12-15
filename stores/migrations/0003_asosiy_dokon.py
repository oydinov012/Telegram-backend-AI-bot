from django.db import migrations


def yarat(apps, schema_editor):
    Store = apps.get_model("stores", "Store")
    if not Store.objects.exists():
        Store.objects.create(name="Asosiy do'kon")


class Migration(migrations.Migration):
    """1-versiya uchun yagona do'kon. Nomini adminda o'zgartirish mumkin."""

    dependencies = [("stores", "0002_postgres_kengaytmalari")]

    operations = [migrations.RunPython(yarat, migrations.RunPython.noop)]
