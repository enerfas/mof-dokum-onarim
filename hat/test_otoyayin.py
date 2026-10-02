"""Otoyayının yerel kapı ve akış testleri; ağ veya canlı yazım yok."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import onay
import otoyayin


def yaz_json(yol, veri):
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")


class OtoYayinTest(unittest.TestCase):
    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        self.addCleanup(self.gecici.cleanup)
        self.kok = Path(self.gecici.name)
        self.patches = [patch.object(otoyayin, "KOK", self.kok),
                        patch.object(otoyayin, "DURUM", self.kok / "durum.json"),
                        patch.object(onay, "DURUM", self.kok / "durum.json")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.taslak = {
            "bolumler": [[f"Başlık {i}", ["Gövde metni."]] for i in range(5)],
            "rapor": {"sadakat_yuzde": 99.5, "belirsiz": 2, "kelime": 1200,
                      "bolum_sayisi": 5, "baslik_onerisi": "Öneri"},
        }
        self.html = "".join(f"<h3>Başlık {i}</h3><p>Gövde metni.</p>" for i in range(5))
        self.dokum = {"ortusme_AB_yuzde": 90, "ortusme_AC_yuzde": 90}
        self.env = {"1": {"yazilar": [{"pid": 101}]}}
        self.durum = {"1": {"adim": {"dokum": "tamam", "kur": "tamam",
                                          "onay": "bekliyor", "yazim": "bekliyor"}}}
        self.kaydet()

    def kaydet(self):
        yaz_json(self.kok / "taslak/1.json", self.taslak)
        (self.kok / "taslak/1.html").write_text(self.html, encoding="utf-8")
        yaz_json(self.kok / "veri/1/dokum_rapor.json", self.dokum)
        yaz_json(self.kok / "envanter.json", self.env)
        yaz_json(self.kok / "durum.json", self.durum)

    def test_yedi_kapi_ayri_ayri_reddeder(self):
        degisiklikler = [
            lambda: self.taslak["rapor"].update(sadakat_yuzde=98.9),
            lambda: self.env["1"].update(yazilar=[]),
            lambda: self.taslak["rapor"].update(belirsiz=4),
            lambda: self.dokum.update(ortusme_AC_yuzde=84.9),
            lambda: setattr(self, "html", self.html.rsplit(
                "<p>Gövde metni.</p>", 1)[0] + "<p>İhlâs.</p>"),
            lambda: self.taslak["bolumler"][0].__setitem__(0, "U" * 61),
            lambda: setattr(self, "html", self.html + "⟦"),
        ]
        beklenen = ["sadakat", "envanter", "belirsiz", "örtüşme", "hâtime", "başlık", "⟦"]
        for i, degistir in enumerate(degisiklikler):
            with self.subTest(kapi=i + 1):
                taslak, html, dokum, env = (deepcopy(self.taslak), self.html,
                                               deepcopy(self.dokum), deepcopy(self.env))
                degistir()
                self.kaydet()
                pid, sebepler = otoyayin.kapilari_dene(1, self.env, self.durum["1"])
                self.assertTrue(any(beklenen[i] in s for s in sebepler), sebepler)
                self.taslak, self.html, self.dokum, self.env = taslak, html, dokum, env
        self.kaydet()
        self.assertEqual(otoyayin.kapilari_dene(1, self.env, self.durum["1"]), (101, []))

    def test_basari_kuru_ve_hata_durma(self):
        yazilan = []
        def sahte_yaz(n):
            yazilan.append(n)
            return 0
        with patch.object(otoyayin, "yaz", side_effect=sahte_yaz):
            once = (self.kok / "durum.json").read_bytes()
            otoyayin.calistir(kuru=True)
            self.assertEqual((self.kok / "durum.json").read_bytes(), once)
            self.assertFalse((self.kok / "logs/otoyayin.log").exists())
            sonuc = otoyayin.calistir(liste_yaz=False)
        self.assertEqual(sonuc["yayinlanan"], [1])
        self.assertEqual(yazilan, [1])
        kayit = json.loads((self.kok / "durum.json").read_text(encoding="utf-8"))["1"]
        self.assertEqual(kayit["otoyayin"]["karar"], "yayinlandi")
        self.assertEqual(kayit["onay"]["pid"], 101)
        self.assertTrue(kayit["onay"]["baslik_degissin"])
        self.assertEqual(kayit["onay"]["not"], "otomatik — kullanıcı izni 29.09.2026")

        # İlk yazım başarısızsa sonraki uygun aday denenmez.
        self.durum["2"] = deepcopy(self.durum["1"])
        self.env["2"] = {"yazilar": [{"pid": 102}]}
        yaz_json(self.kok / "taslak/2.json", self.taslak)
        (self.kok / "taslak/2.html").write_text(self.html, encoding="utf-8")
        yaz_json(self.kok / "veri/2/dokum_rapor.json", self.dokum)
        self.kaydet()
        yazilan.clear()
        with patch.object(otoyayin, "yaz", side_effect=lambda n: yazilan.append(n) or 1):
            sonuc = otoyayin.calistir(liste_yaz=False)
        self.assertEqual(yazilan, [2])
        self.assertTrue(sonuc["hata"])


if __name__ == "__main__":
    unittest.main()
