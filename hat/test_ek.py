"""Ek liste (site taraması 23.10.2026) testleri; ağ veya canlı yazım yok."""

from __future__ import annotations

import json
import unittest

import devam
import kur
import yaz


class EkListeTest(unittest.TestCase):
    def test_ek_dergahtan_sonra_secilir(self):
        liste = {"5:1": {"bolum": 5, "kategori": "anlamsiz", "dokum_gerekli": True},
                 "7:2": {"bolum": 7, "kategori": "eksik", "dokum_gerekli": False},
                 "1002:3": {"bolum": 1002, "kategori": "anlamsiz", "dokum_gerekli": True},
                 "1001:4": {"bolum": 1001, "kategori": "anlamsiz", "dokum_gerekli": True}}
        gerekli, diger = devam.secilecekler({}, liste, 4)
        self.assertEqual(gerekli + diger, [5, 7, 1001, 1002])

    def test_ek_kaynak_satiri_ve_video_semasi(self):
        ek = {"baslik": "8. Mesnevî'de Felsefe", "slug": "8-mesnevide-felsefe", "dergah": False, "yukleme": "20200105"}
        govde = kur.html_kur(1001, "p4EXpzzxGTk", "Giriş.", [("Başlık", ["Metin."])], 0, "5 Ocak 2020", ek)
        self.assertIn("Kaynak:</strong> Mustafa Özbağ Efendi, «8. Mesnevî'de Felsefe» (5 Ocak 2020)</p>", govde)
        self.assertNotIn("Dergâh Sohbetleri</a>", govde)
        ld = json.loads(govde.split('<script type="application/ld+json">')[1].split("</script>")[0])
        self.assertEqual((ld["name"], ld["uploadDate"]), ("8. Mesnevî'de Felsefe", "2020-01-05T00:00:00Z"))
        self.assertIn("1001. Dergâh Sohbeti", kur.html_kur(1001, "x", "G.", [("B", ["M."])], 0, "") or "")

    def test_ek_dergah_seri_bagi(self):
        ek = {"baslik": "261. Dergâh Sohbeti: Âdâb", "slug": "261", "dergah": True}
        self.assertIn("Dergâh Sohbetleri</a>", kur.html_kur(1001, "x", "G.", [("B", ["M."])], 0, "", ek))

    def test_sozluk_kutusu_korunur_aciklama_kalir(self):
        kutu = ('<!-- mof:glossary-related -->\n<!-- wp:paragraph -->\n<p><strong>İlgili Sözlük Terimleri:</strong> '
                '<a href="#zikir">Zikir</a></p>\n<!-- /wp:paragraph -->')
        yedek = {"wp_posts": {"post_content": "<p>eski</p>\n\n" + kutu + "\n\n<!-- mof:videoobject-schema -->x"},
                 "wp_postmeta": {"rank_math_description": "Var olan açıklama"}}
        alanlar = {"content": "<p>yeni</p>\n<!-- mof:videoobject-schema -->\n<script>{}</script>\n",
                   "meta": {"rank_math_description": "Giriş"}}
        sonuc = yaz.ek_uygula(alanlar, yedek)
        self.assertLess(sonuc["content"].index("İlgili Sözlük"), sonuc["content"].index("mof:videoobject-schema"))
        self.assertEqual(sonuc["content"].count("mof:glossary-related"), 1)
        self.assertNotIn("rank_math_description", sonuc["meta"])

    def test_bos_aciklama_doldurulur(self):
        yedek = {"wp_posts": {"post_content": "<p>eski</p>"}, "wp_postmeta": {"rank_math_description": None}}
        sonuc = yaz.ek_uygula({"content": "<p>yeni</p>", "meta": {"rank_math_description": "Giriş"}}, yedek)
        self.assertEqual(sonuc["meta"]["rank_math_description"], "Giriş")
        self.assertEqual(sonuc["content"], "<p>yeni</p>")


if __name__ == "__main__":
    unittest.main()
