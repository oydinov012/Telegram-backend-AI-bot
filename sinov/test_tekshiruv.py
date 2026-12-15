from tekshiruv import Nakladnoy, Qator, narxni_tikla, tekshir


def qator(miqdor, narx, summa, **q):
    asos = {**dict.fromkeys(Qator.model_fields), "is_bonus": False}
    return Qator(**{**asos, "raw_name": "tovar", "quantity": miqdor, "unit_price": narx, "line_total": summa, **q})


def nakladnoy(*qatorlar, **q):
    return Nakladnoy(**{**dict.fromkeys(Nakladnoy.model_fields), "items": list(qatorlar), **q})


def test_togri_nakladnoy():
    assert tekshir(nakladnoy(qator(2, 400000, 800000), total=800000)) == []


def test_kasr_narx_yaxlitlanadi():
    assert tekshir(nakladnoy(qator(12, 5416.66, 65000), total=65000)) == []


def test_foizli_chegirma():
    assert tekshir(nakladnoy(qator(10, 1000, 9000, discount_percent=10), total=9000)) == []


def test_yigindi_chegirmadan_keyingi_tolovga_teng():
    assert tekshir(nakladnoy(qator(12, 10013, 120156), total=130000, payable=120156)) == []


def test_notogri_qator_topiladi():
    xatolar = tekshir(nakladnoy(qator(2, 400000, 300000), total=300000))
    assert len(xatolar) == 1 and "1-qator" in xatolar[0]


def test_notogri_yigindi_topiladi():
    assert "yig'indisi" in tekshir(nakladnoy(qator(1, 5000, 5000), total=7000))[0]


def test_bosh_natija_xato():
    assert tekshir(nakladnoy(total=100))
    assert tekshir(nakladnoy(qator(None, 100, 100), total=100))
    assert tekshir(nakladnoy(qator(1, None, None), total=100))
    assert tekshir(nakladnoy(qator(1, 100, 100)))


def test_summasiz_qator_hisoblanadi():
    # Qo'lda yozilgan "10 x 12500" ko'rinishidagi qatorlar.
    n = nakladnoy(qator(10, 12500, None), qator(5, 21000, None), total=230000)
    assert tekshir(n) == []


def test_summasiz_qator_jamiga_mos_kelmasa_xato():
    assert "yig'indisi" in tekshir(nakladnoy(qator(10, 12500, None), total=999))[0]


def test_narxsiz_qator_summasi_olinadi():
    assert tekshir(nakladnoy(qator(3, None, 45000), total=45000)) == []


def test_bonus_qator_jamiga_kirmaydi():
    n = nakladnoy(qator(2, 100, 200), qator(1, 50, 50, is_bonus=True), total=200)
    assert tekshir(n) == []


def test_summa_deb_oqilgan_narx_tiklanadi():
    # "6 x 24.000" va "4 x 45.000": jami 324.000
    n = narxni_tikla(nakladnoy(qator(6, None, 24000), qator(4, None, 45000), total=324000))
    assert [q.unit_price for q in n.items] == [24000, 45000]
    assert tekshir(n) == []


def test_haqiqiy_summa_tegilmaydi():
    n = narxni_tikla(nakladnoy(qator(6, None, 24000), qator(4, None, 45000), total=69000))
    assert [q.line_total for q in n.items] == [24000, 45000]
