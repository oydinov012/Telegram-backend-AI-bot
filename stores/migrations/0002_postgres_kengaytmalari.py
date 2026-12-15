from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations
from pgvector.django import VectorExtension


class Migration(migrations.Migration):
    """Nom bo'yicha (pg_trgm) va tavsif bo'yicha (pgvector) qidiruv uchun."""

    dependencies = [("stores", "0001_initial")]

    operations = [TrigramExtension(), VectorExtension()]
