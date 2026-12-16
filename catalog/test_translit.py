from django.test import SimpleTestCase

from .translit import skelet


class SkeletTest(SimpleTestCase):
    def assertBirXil(self, *yozuvlar):
        self.assertEqual(len({skelet(y) for y in yozuvlar}), 1, [skelet(y) for y in yozuvlar])

    def test_kirill_va_lotin(self):
        self.assertBirXil("Брекфаст", "Brekfast", "BREKFAST")
        self.assertBirXil("Жасмин", "Jasmin")
        self.assertBirXil("Цейлон", "Ceylon", "Tseylon", "Seylon")
        self.assertBirXil("Хлеб", "Xleb", "Hleb", "Khleb")
        self.assertBirXil("Дўстлик", "Do'stlik", "Doʻstlik")
        self.assertBirXil("Шоколад", "Shokolad")
        self.assertBirXil("Чой", "Choy", "Choi")
        self.assertBirXil("Қанд", "Qand", "Канд")
        self.assertBirXil("Евро", "Yevro", "Evro")
        self.assertBirXil("Касса", "Kassa", "Kasa")
        self.assertBirXil("Кока-кола", "Coca-cola")

    def test_raqamlar_va_kirillga_oxshash_harflar(self):
        self.assertBirXil("СО54070", "SO54070", "so54070")
        self.assertEqual(skelet("Пакетик 100x2"), "paketik 100x2")  # 100 qisqarmaydi

    def test_bosh_joylar(self):
        self.assertEqual(skelet("  100гр   Брекфаст "), "100gr brekfast")
