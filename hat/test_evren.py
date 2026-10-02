"""Evren bölümleme yedeği sınamaları; gerçek ağ isteği göndermez."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import evren
import kur


class SahteSaat:
    def __init__(self):
        self.an = 1000.0
        self.beklemeler = []

    def simdi(self):
        return self.an

    def uyu(self, sure):
        self.beklemeler.append(sure)
        self.an += sure


class SahteYanit(io.BytesIO):
    def __init__(self, icerik, kalan="10000000"):
        super().__init__(json.dumps({"choices": [{"message": {"content": icerik}}]}).encode())
        self.headers = {"X-Evren-Daily-Remaining-Tokens": kalan}


class EvrenTest(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.klasor = Path(gecici.name)
        self.saat = SahteSaat()
        self.anahtar = "evren_llm_sahte_anahtar"
        yamalar = [
            patch.object(evren, "SON_YOLU", self.klasor / "evren_son.json"),
            patch.object(evren, "KILIT_YOLU", self.klasor / "evren_son.lock"),
            patch.object(evren, "KULLANIM_LOG", self.klasor / "evren_kullanim.log"),
            patch.object(evren, "_env_oku", return_value=("sahte.test", self.anahtar)),
            patch.object(evren, "SAAT", self.saat.simdi),
            patch.object(evren, "UYU", self.saat.uyu),
            patch.object(evren, "_son_istek", 0.0),
            patch.object(evren, "_istek_sayisi", 0),
            patch.object(evren.urllib.request, "urlopen",
                         side_effect=AssertionError("gerçek ağ isteği yasak")),
        ]
        for yama in yamalar:
            yama.start()
            self.addCleanup(yama.stop)

    @staticmethod
    def json_yanit():
        return '{"giris":"özet","baslik_onerisi":"başlık","bolumler":[]}'

    def test_iki_istek_arasi_62_saniye_ve_kalici_sayac(self):
        with patch.object(evren.urllib.request, "urlopen",
                          side_effect=[SahteYanit(self.json_yanit()), SahteYanit(self.json_yanit()),
                                       SahteYanit(self.json_yanit())]) as ac:
            istemci = evren.EvrenIstemci()
            istemci.sohbet("istem", ["m1"])
            istemci.sohbet("istem", ["m1"])
            # Yeni süreçteki bellek sayacı sıfırlansa da dosya korunur.
            evren._son_istek = 0.0
            istemci.sohbet("istem", ["m1"])
        self.assertEqual(ac.call_count, 3)
        self.assertEqual(self.saat.beklemeler, [62.0, 62.0])
        self.assertEqual(evren.istek_sayisi(), 3)
        self.assertEqual(json.loads((self.klasor / "evren_son.json").read_text())["son_istek"], 1124.0)
        self.assertEqual(json.loads(ac.call_args.args[0].data)["max_tokens"], 8000)
        self.assertEqual(ac.call_args.kwargs["timeout"], 180)

    def test_429_retry_after_ayni_model(self):
        hata = urllib.error.HTTPError("https://sahte.test", 429, "limit",
                                       {"Retry-After": "7"}, io.BytesIO(b""))
        with patch.object(evren.urllib.request, "urlopen",
                          side_effect=[hata, SahteYanit(self.json_yanit())]) as ac:
            model, _ = evren.EvrenIstemci().sohbet("istem", ["m1", "m2"])
        self.assertEqual(model, "m1")
        self.assertEqual(ac.call_count, 2)
        self.assertEqual(self.saat.beklemeler, [7.0])
        self.assertEqual([json.loads(c.args[0].data)["model"] for c in ac.call_args_list], ["m1", "m1"])

    def test_bos_icerik_siradaki_model(self):
        with patch.object(evren.urllib.request, "urlopen",
                          side_effect=[SahteYanit(None), SahteYanit(self.json_yanit())]) as ac:
            model, _ = evren.EvrenIstemci().sohbet("istem", ["m1", "m2"])
        self.assertEqual(model, "m2")
        self.assertEqual(ac.call_count, 2)
        self.assertEqual(self.saat.beklemeler, [62.0])

    def test_503_ve_gecersiz_json_siradaki_modeller(self):
        hata = urllib.error.HTTPError("https://sahte.test", 503, "yoğun", {}, io.BytesIO(b""))
        with patch.object(evren.urllib.request, "urlopen",
                          side_effect=[hata, SahteYanit("{bozuk"), SahteYanit(self.json_yanit())]) as ac:
            model, _ = evren.EvrenIstemci().sohbet("istem", ["m1", "m2", "m3"])
        self.assertEqual(model, "m3")
        self.assertEqual(ac.call_count, 3)
        self.assertEqual(self.saat.beklemeler, [62.0, 62.0])

    def test_json_citi_ayristirilir(self):
        with patch.object(evren.urllib.request, "urlopen",
                          return_value=SahteYanit("```json\n" + self.json_yanit() + "\n```")):
            model, veri = evren.EvrenIstemci().sohbet("istem", ["m1"], dogrula=lambda j: "giris" in j)
        self.assertEqual(model, "m1")
        self.assertEqual(veri["giris"], "özet")

    def test_tum_evren_modelleri_basarisizsa_gemini(self):
        cevap = {"giris": "özet", "baslik_onerisi": "başlık",
                 "bolumler": [{"ilk_cumle": i, "baslik": f"Bölüm {i}"} for i in range(8)]}
        with patch.object(evren.urllib.request, "urlopen",
                          side_effect=[SahteYanit(None) for _ in range(4)]) as ac, \
             patch.object(kur, "Istekci") as gemini_sahte:
            gemini_sahte.return_value.sor.return_value = ("gemini-sahte", cevap)
            sonuc = kur.bolumleme_iste(1, [f"Cümle {i}." for i in range(8)])
        self.assertEqual(sonuc["model"], "gemini-sahte")
        self.assertEqual(gemini_sahte.return_value.sor.call_count, 1)
        self.assertEqual([json.loads(c.args[0].data)["model"] for c in ac.call_args_list],
                         kur.EVREN_BOLUMLEME_MODELLERI)

    def test_gecerli_evren_yaniti_model_etiketi(self):
        cevap = {"giris": "özet", "baslik_onerisi": "başlık",
                 "bolumler": [{"ilk_cumle": i, "baslik": f"Bölüm {i}"} for i in range(8)]}
        with patch.object(kur, "EvrenIstemci") as evren_sahte, \
             patch.object(kur, "Istekci") as gemini_sahte:
            evren_sahte.return_value.sohbet.return_value = ("gemma-4-31b", cevap)
            sonuc = kur.bolumleme_iste(1, [f"Cümle {i}." for i in range(8)])
            dogrula = evren_sahte.return_value.sohbet.call_args.kwargs["dogrula"]
        self.assertTrue(dogrula(cevap))
        self.assertEqual(sonuc["model"], "evren/gemma-4-31b")
        gemini_sahte.assert_not_called()

    def test_uzun_istem_evreni_atlar(self):
        cevap = {"giris": "özet", "baslik_onerisi": "başlık", "bolumler": []}
        with patch.object(kur, "EvrenIstemci") as evren_sahte, \
             patch.object(kur, "Istekci") as gemini_sahte:
            gemini_sahte.return_value.sor.return_value = ("gemini-sahte", cevap)
            sonuc = kur.bolumleme_iste(1, ["x" * 200001])
        self.assertEqual(sonuc["model"], "gemini-sahte")
        evren_sahte.assert_not_called()

    def test_logda_anahtar_yok(self):
        with patch.object(evren.urllib.request, "urlopen", return_value=SahteYanit(self.json_yanit())):
            evren.EvrenIstemci().sohbet("istem", ["m1"])
        gunluk = (self.klasor / "evren_kullanim.log").read_text(encoding="utf-8")
        self.assertNotIn("evren_llm_", gunluk)
        self.assertEqual(json.loads(gunluk)["gunluk_kalan_token"], "10000000")


if __name__ == "__main__":
    unittest.main()
