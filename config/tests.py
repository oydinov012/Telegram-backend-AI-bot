from django.db import connection
from django.test import TestCase


class HealthTest(TestCase):
    def test_baza_va_redis_ishlaydi(self):
        self.assertEqual(self.client.get("/health/").content, b"ok")

    def test_postgres_kengaytmalari_ornatilgan(self):
        with connection.cursor() as c:
            c.execute("SELECT extname FROM pg_extension")
            self.assertLessEqual({"vector", "pg_trgm"}, {q[0] for q in c.fetchall()})
