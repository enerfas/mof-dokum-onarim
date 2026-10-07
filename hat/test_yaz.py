"""yaz.py doğrulama yardımcıları; ağ isteği göndermez."""

import unittest

import yaz


class TipografiTest(unittest.TestCase):
    def test_kivrik_kesme_duz_sayilir(self):
        # WordPress canlı sayfada «Allâh'a» → «Allâh’a» yazar; ilk h3 araması buna takılmamalı (32. sohbet, 04.10.2026)
        canli = "…  Haram ve Allâh’a   Yakınlık “Tesettür” – Adab …"
        self.assertIn(yaz.tipografi_norm("Haram ve Allâh'a Yakınlık"), yaz.tipografi_norm(canli))
        self.assertIn(yaz.tipografi_norm('"Tesettür" - Adab ...'), yaz.tipografi_norm(canli))

    def test_baska_baslik_bulunmaz(self):
        self.assertNotIn(yaz.tipografi_norm("Haram ve Allâh'a Uzaklık"),
                         yaz.tipografi_norm("Haram ve Allâh’a Yakınlık"))


if __name__ == "__main__":
    unittest.main()
