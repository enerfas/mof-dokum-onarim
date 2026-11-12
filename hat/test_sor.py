"""Istekci yanıt ve model yedeği sınamaları; ağ isteği göndermez."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import dokum


class SorTest(unittest.TestCase):
    def setUp(self):
        self.gecici = tempfile.TemporaryDirectory()
        self.addCleanup(self.gecici.cleanup)
        self.klasor = Path(self.gecici.name)
        self.yamalar = [
            patch.object(dokum, "anahtar_oku", return_value="sahte"),
            patch.object(dokum.urllib.request, "urlopen",
                         side_effect=AssertionError("gerçek ağ isteği yasak")),
            patch.object(dokum.kota, "izin", return_value=True),
            patch.object(dokum.time, "sleep"),
            patch.object(dokum, "KULLANIM_LOG", self.klasor / "kullanim.log"),
            patch.object(dokum.kota, "YOL", self.klasor / "kota.json"),
            patch.object(dokum.Istekci, "_calisma_kapali", set()),
            patch.object(dokum.Istekci, "_calisma_kota_kapali", set()),
            patch.object(dokum.Istekci, "_calisma_ardisik_503", {}),
            patch.object(dokum.Istekci, "_calisma_son_ses", {}),
            patch.object(dokum.Istekci, "_calisma_thinking_kapali", set()),
            patch.object(dokum.Istekci, "_calisma_hakem_kota_doldu", False),
        ]
        for yama in self.yamalar:
            yama.start()
            self.addCleanup(yama.stop)
        self.istekci = dokum.Istekci(1, self.klasor)

    @staticmethod
    def cevap(metin=None, finish="STOP", parts=True, ses=False, token=None):
        icerik = {"parts": [{"audioTranscription": {"text": metin}}] if ses
                  else [{"text": metin}]} if parts else {}
        return io.BytesIO(json.dumps({"candidates": [{"finishReason": finish,
                                                      "content": icerik}],
                                    "usageMetadata": {"promptTokenCount": token} if token else {}}).encode())

    @staticmethod
    def kota_hatasi(*quota_ids, mesaj="quota PerDay limit: 0", retry_delay="2s"):
        govde = {"error": {"message": mesaj, "details": [
            {"violations": [{"quotaId": q, "quotaValue": "18",
                             "quotaMetric": "requests"} for q in quota_ids]},
            {"retryDelay": retry_delay}]}}
        return urllib.error.HTTPError("sahte", 429, "kota", {},
                                      io.BytesIO(json.dumps(govde).encode()))

    def test_parts_yoksa_siradaki_model(self):
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[self.cevap(finish="SAFETY", parts=False), self.cevap("tamam")]) as ac:
            model, metin = self.istekci.sor(None, "B", ["m1", "m2"], "istem")
        self.assertEqual((model, metin), ("m2", "tamam"))
        self.assertEqual(ac.call_count, 2)
        self.assertEqual(self.istekci.kullanim[0]["finishReason"], "SAFETY")

    def test_kesik_json_siradaki_model(self):
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[self.cevap('{"yarim":"'), self.cevap('{"tam": true}')]) as ac:
            model, veri = self.istekci.sor(None, "hakem", ["m1", "m2"], "istem", json_cevap=True)
        self.assertEqual((model, veri), ("m2", {"tam": True}))
        self.assertEqual(ac.call_count, 2)
        self.assertEqual(json.loads(ac.call_args_list[0].args[0].data)["generationConfig"]["maxOutputTokens"], 65536)

    def test_iki_503_sonrasi_model_degiser(self):
        cagri = []

        def sahte(req, timeout):
            model = req.full_url.split("/models/")[1].split(":")[0]
            cagri.append(model)
            if model == "m1":
                raise urllib.error.HTTPError(req.full_url, 503, "yoğun", {}, io.BytesIO("yoğun".encode()))
            return self.cevap("tamam")

        with patch.object(dokum.urllib.request, "urlopen", side_effect=sahte), \
             patch.object(dokum.time, "sleep") as bekle:
            for _ in range(2):
                self.assertEqual(self.istekci.sor(None, "B", ["m1", "m2"], "istem")[0], "m2")
            self.assertIn("m1", self.istekci.kapali)
            diger_bolum = dokum.Istekci(2, self.klasor)
            self.assertEqual(diger_bolum.sor(None, "B", ["m1", "m2"], "istem")[0], "m2")
            with self.assertRaises(RuntimeError):
                self.istekci.sor(None, "B", ["m1"], "istem")
        self.assertEqual(cagri, ["m1", "m1", "m2", "m1", "m1", "m2", "m2"])
        self.assertEqual([x.args[0] for x in bekle.call_args_list], [20, 20])

    def test_b_uc_kat_uzun_gecersiz(self):
        self.assertTrue(dokum.cokuyor("kelime " * 300, 100))
        self.assertFalse(dokum.cokuyor("kelime " * 100, 100))

    def test_cokus_nedeni_sinirlar(self):
        self.assertIsNone(dokum.cokus_nedeni("kelime " * 100, 100))
        self.assertIn("az", dokum.cokus_nedeni("kelime " * 60, 100))
        self.assertIn("çok", dokum.cokus_nedeni("kelime " * 150, 100))
        self.assertIsNone(dokum.cokus_nedeni("kelime " * 150, 100, a_ust=120))
        self.assertIsNone(dokum.cokus_nedeni("kelime " * 60, 100, a_alt=80))
        self.assertIn("5 kez", dokum.cokus_nedeni("Amin. " * 5 + "kelime " * 95, 100))
        self.assertIsNotNone(dokum.cokus_nedeni("kelime " * 100, 0))

    def test_b_olcutler_zikirle_biten_kayit(self):
        # 40 dk kayıt, A tek parça 2000 sözcük; altyazıya göre konuşma ilk 30 dakikada, son 10 dk zikir
        (self.klasor / "A_tam.txt").write_text("kelime " * 2000, encoding="utf-8")
        (self.klasor / "altyazi_zamanli.txt").write_text("\n".join(
            f"[00:{d:02d}:00] " + "soz " * (60 if d < 30 else 5) for d in range(40)), encoding="utf-8")
        olcut = dokum.b_olcutler(self.klasor, 40 * 60, 2000, dokum.parca_plan(40 * 60, "B"))
        for duz, _, _ in olcut:
            self.assertAlmostEqual(duz, 2000 / 3)
        # ilk parça: konuşma burada yoğun → üst ölçüt büyür, alt ölçüt düz payda kalır
        self.assertGreater(olcut[0][2], 800)
        self.assertAlmostEqual(olcut[0][1], 2000 / 3)
        # son parça: konuşmanın azı burada → alt ölçüt küçülür, üst ölçüt düz payın altına inmez
        self.assertLess(olcut[2][1], 400)
        self.assertAlmostEqual(olcut[2][2], 2000 / 3)

    def test_b_olcutler_altyazi_yoksa_duz(self):
        (self.klasor / "A_tam.txt").write_text("kelime " * 900, encoding="utf-8")
        plan = dokum.parca_plan(40 * 60, "B")
        self.assertEqual(dokum.b_olcutler(self.klasor, 40 * 60, 900, plan), [(300.0, 300.0, 300.0)] * 3)

    def test_b_son_parca_zikir_isaretiyle_kabul(self):
        (self.klasor / "A_tam.txt").write_text("kelime " * 1000, encoding="utf-8")
        (self.klasor / "B_00.txt").write_text("kelime " * 480, encoding="utf-8")
        (self.klasor / "B_01.txt").write_text("kelime " * 500, encoding="utf-8")
        (self.klasor / "B_plan_900.json").write_text("{}", encoding="utf-8")
        adaylar = ["kelime " * 50, "Amin. [zikir]"]

        def sahte_sor(ses, adim, modeller, istem=None, json_cevap=False, dogrula=None, **_):
            for model, metin in zip(modeller, adaylar):
                if dogrula(metin):
                    return model, metin
            raise RuntimeError("kullanılabilir model kalmadı")

        with patch.object(dokum, "parcala"), patch.object(self.istekci, "sor", side_effect=sahte_sor):
            metin = dokum.metinleri_uret(self.istekci, self.klasor / "ses.m4a",
                                         40 * 60, self.klasor, "B", 1000)
        self.assertTrue(metin.endswith("Amin. [zikir]"))
        red = sorted((self.klasor / "_red").glob("B_02_*.txt"))
        self.assertEqual(len(red), 1)
        self.assertTrue(red[0].read_text(encoding="utf-8").startswith("# az:"))

    def test_dakikalik_429_ayni_modelde_yeniden_dener(self):
        hata = urllib.error.HTTPError("sahte", 429, "kota", {}, io.BytesIO(
            b'{"error":{"message":"token limit: 10000", "details":[{"retryDelay":"2s"}]}}'))
        cevap = io.BytesIO(json.dumps({"candidates": [{"finishReason": "STOP",
            "content": {"parts": [{"audioTranscription": {"text": "tamam"}}]}}]}).encode())
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[hata, cevap]) as ac, \
             patch.object(dokum.time, "sleep") as bekle, \
             patch.object(dokum.kota, "doldur") as doldur:
            self.assertEqual(self.istekci.sor(None, "A-0", [dokum.TRANSKRIPT]),
                             (dokum.TRANSKRIPT, "tamam"))
        self.assertEqual(ac.call_count, 2)
        bekle.assert_called_once_with(7.0)
        doldur.assert_not_called()
        self.assertNotIn(dokum.TRANSKRIPT, self.istekci.kapali)
        self.assertEqual(self.istekci.kullanim[0]["beklemeler"][0]["neden"], "dakikalik_429")

    def test_karisik_ihlaller_dakikalik_ve_kayit_tam(self):
        hata = self.kota_hatasi("RequestsPerDay", "TokensPerMinute",
                                mesaj="quota PerDay limit: 0 " + "x" * 5100)
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[hata, self.cevap("tamam")]) as ac, \
             patch.object(dokum.time, "sleep") as bekle, \
             patch.object(dokum.kota, "doldur") as doldur:
            self.assertEqual(self.istekci.sor(None, "A-0", [dokum.TRANSKRIPT], "istem"),
                             (dokum.TRANSKRIPT, "tamam"))
        self.assertEqual(ac.call_count, 2)
        bekle.assert_called_once_with(7.0)
        doldur.assert_not_called()
        kayit = json.loads(self.istekci.kullanim_yolu.read_text(encoding="utf-8"))[0]
        self.assertEqual([x["quotaId"] for x in kayit["ihlaller"]],
                         ["RequestsPerDay", "TokensPerMinute"])
        self.assertEqual(kayit["ihlaller"][1]["quotaValue"], "18")
        self.assertEqual(kayit["ihlaller"][1]["quotaMetric"], "requests")
        self.assertEqual(kayit["retryDelay"], "2s")
        self.assertEqual(len(kayit["hata"]), len("HTTP 429: ") + 5000)

    def test_gunluk_429_teyitle_kota_doldu(self):
        self.assertTrue(dokum.gunluk_429('{"error":{"message":"quota PerDay limit: 0"}}'))
        self.assertFalse(dokum.gunluk_429('{"error":{"message":"limit: 0"}}'))
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[self.kota_hatasi("RequestsPerDay"),
                                       self.kota_hatasi("RequestsPerDay")]) as ac, \
             patch.object(dokum.time, "sleep") as bekle, \
             patch.object(dokum.kota, "doldur") as doldur:
            with self.assertRaises(dokum.KotaDoldu):
                self.istekci.sor(None, "C-0", [dokum.TRANSKRIPT])
        self.assertEqual(ac.call_count, 2)
        bekle.assert_called_once_with(65)
        doldur.assert_called_once_with(dokum.TRANSKRIPT)
        self.assertIn(dokum.TRANSKRIPT, self.istekci.kapali)
        self.assertEqual(len(self.istekci.kullanim), 2)
        self.assertEqual(self.istekci.kullanim[0]["beklemeler"][0]["neden"],
                         "gunluk_429_teyit")

    def test_gunluk_429_teyitte_basari(self):
        with patch.object(dokum.urllib.request, "urlopen",
                          side_effect=[self.kota_hatasi("RequestsPerDay"),
                                       self.cevap("tamam")]) as ac, \
             patch.object(dokum.time, "sleep") as bekle, \
             patch.object(dokum.kota, "doldur") as doldur:
            self.assertEqual(self.istekci.sor(None, "C-0", [dokum.TRANSKRIPT], "istem"),
                             (dokum.TRANSKRIPT, "tamam"))
        self.assertEqual(ac.call_count, 2)
        bekle.assert_called_once_with(65)
        doldur.assert_not_called()
        self.assertNotIn(dokum.TRANSKRIPT, self.istekci.kapali)

    def test_b_yetmis_dakika_bes_parca(self):
        self.assertEqual(dokum.parca_plan(70 * 60, "B"),
                         [(0, 840), (840, 840), (1680, 840), (2520, 840), (3360, 840)])

    def test_b_kirk_dakika_uc_parca(self):
        self.assertEqual(dokum.parca_plan(40 * 60, "B"),
                         [(0, 800), (800, 800), (1600, 800)])

    def test_eski_b_parcalari_onbellekten_kullanilir(self):
        (self.klasor / "B_00.txt").write_text("eski ilk", encoding="utf-8")
        (self.klasor / "B_01.txt").write_text("eski son", encoding="utf-8")
        with patch.object(dokum, "parcala") as kes:
            metin = dokum.metinleri_uret(self.istekci, self.klasor / "ses.m4a",
                                         40 * 60, self.klasor, "B")
        self.assertEqual(metin, "eski ilk eski son")
        kes.assert_not_called()
        self.assertFalse((self.klasor / "B_plan_900.json").exists())

    def test_ses_zaman_asimi_ve_bilinmeyen_limit(self):
        ses = self.klasor / "parca.mp3"
        ses.write_bytes(b"sahte ses")
        with patch.object(dokum.urllib.request, "urlopen", side_effect=lambda *a, **k: self.cevap("tamam")) as ac, \
             patch.object(dokum.time, "monotonic", return_value=0), \
             patch.object(dokum.time, "sleep") as bekle:
            for _ in range(2):
                self.istekci.sor(ses, "B-0", ["m1"], "istem", parca_suresi_sn=3000)
        self.assertEqual([c.kwargs["timeout"] for c in ac.call_args_list], [580, 580])
        bekle.assert_not_called()

    def test_transcribe_token_hizina_gore_bekler(self):
        ses = self.klasor / "parca.mp3"
        ses.write_bytes(b"sahte ses")
        saat = iter([0, 10, 10])
        with patch.object(dokum.urllib.request, "urlopen", side_effect=[
                self.cevap("ilk", ses=True, token=30000),
                self.cevap("ikinci", ses=True)]) as ac, \
             patch.object(dokum.time, "monotonic", side_effect=lambda: next(saat)), \
             patch.object(dokum.time, "sleep") as bekle:
            self.istekci.sor(ses, "A-0", [dokum.TRANSKRIPT], parca_suresi_sn=1200)
            self.istekci.sor(ses, "A-1", [dokum.TRANSKRIPT], parca_suresi_sn=1200)
        self.assertEqual(ac.call_count, 2)
        bekle.assert_called_once_with(175)
        self.assertEqual(self.istekci.kullanim[1]["beklemeler"][0]["neden"], "ses_token_araligi")

    def test_a_max_tokens_iki_yariya_bolunur(self):
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")

        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(f"{bas}-{uzunluk}".encode())

        with patch.object(dokum, "parcala", side_effect=parcala) as kes, \
             patch.object(dokum.urllib.request, "urlopen", side_effect=[
                 self.cevap(finish="MAX_TOKENS", ses=True),
                 self.cevap("ilk yarı", ses=True),
                 self.cevap("ikinci yarı", ses=True)]) as ac:
            metin = dokum.metinleri_uret(self.istekci, ses, 600, self.klasor, "A")
        self.assertEqual(metin, "ilk yarı ikinci yarı")
        self.assertEqual([c.args[2:] for c in kes.call_args_list],
                         [(0, 600), (0, 300), (300, 300)])
        self.assertEqual(ac.call_count, 3)
        self.assertEqual((self.klasor / "A_00a.txt").read_text(encoding="utf-8").strip(), "ilk yarı")
        self.assertEqual((self.klasor / "A_00b.txt").read_text(encoding="utf-8").strip(), "ikinci yarı")
        self.assertEqual((self.klasor / "A_tam.txt").read_text(encoding="utf-8").strip(), metin)

    def test_thinking_400_alansiz_tekrar(self):
        hata = urllib.error.HTTPError("sahte", 400, "INVALID_ARGUMENT", {}, io.BytesIO(
            b'{"error":{"status":"INVALID_ARGUMENT","message":"thinkingConfig unsupported"}}'))
        model = "gemini-3.5-flash"
        with patch.object(dokum.urllib.request, "urlopen", side_effect=[
                hata, self.cevap("tamam"), self.cevap("sonra")]) as ac:
            self.istekci.sor(None, "B-0", [model], "istem")
            self.istekci.sor(None, "B-1", [model], "istem")
        configler = [json.loads(c.args[0].data)["generationConfig"] for c in ac.call_args_list]
        self.assertEqual(configler[0]["thinkingConfig"], {"thinkingLevel": "low"})
        self.assertTrue(all("thinkingConfig" not in c for c in configler[1:]))
        self.assertTrue(all(c["maxOutputTokens"] == 65536 for c in configler))

    def test_gemini_2_thinking_budget_sifir(self):
        with patch.object(dokum.urllib.request, "urlopen", return_value=self.cevap("tamam")) as ac:
            self.istekci.sor(None, "B-0", ["gemini-2.5-flash"], "istem")
        config = json.loads(ac.call_args.args[0].data)["generationConfig"]
        self.assertEqual(config["thinkingConfig"], {"thinkingBudget": 0})

    def test_429_token_siniri_kaydedilir(self):
        govde = {"error": {"message": "rate limit", "details": [
            {"violations": [{"quotaId": "GenerateContentInputTokensPerModelPerMinute-FreeTier",
                             "quotaValue": "12000", "quotaMetric": "tokens"}]},
            {"retryDelay": "1s"}]}}
        hata = urllib.error.HTTPError("sahte", 429, "kota", {},
                                      io.BytesIO(json.dumps(govde).encode()))
        model = "gemini-3-flash-preview"
        with patch.object(dokum.urllib.request, "urlopen", side_effect=[hata, self.cevap("tamam")]):
            self.istekci.sor(None, "B-0", [model], "istem")
        self.assertEqual(dokum.kota.girdi_token_dk(model), 12000)
        self.assertEqual(json.loads(dokum.kota.YOL.read_text(encoding="utf-8"))[
            dokum.kota.TOKEN_LIMITLERI_ALANI][model], 12000)

    def test_a_bos_dokum_iki_yariya_bolunur(self):
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")

        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(f"{bas}-{uzunluk}".encode())

        with patch.object(dokum, "parcala", side_effect=parcala) as kes, \
             patch.object(dokum.urllib.request, "urlopen", side_effect=[
                 self.cevap(parts=False),                       # STOP ama içerik yok
                 self.cevap("ilk yarı", ses=True),
                 self.cevap("ikinci yarı", ses=True)]) as ac:
            metin = dokum.metinleri_uret(self.istekci, ses, 600, self.klasor, "A")
        self.assertEqual(metin, "ilk yarı ikinci yarı")
        self.assertEqual([c.args[2:] for c in kes.call_args_list],
                         [(0, 600), (0, 300), (300, 300)])
        self.assertEqual(ac.call_count, 3)

    def test_c_zikir_kuyrugunda_bos_dokum_kabul_edilir(self):
        # 20 dk kayıt: altyazıya göre ilk 15 dk konuşma, son 5 dk zikir; C'nin son parçası (765–1200 sn) boş döner
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")
        (self.klasor / "altyazi_zamanli.txt").write_text("\n".join(
            f"[00:{d:02d}:00] " + "soz " * (60 if d < 13 else 5) for d in range(20)), encoding="utf-8")

        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(b"parca")

        with patch.object(dokum, "parcala", side_effect=parcala), \
             patch.object(dokum.urllib.request, "urlopen", side_effect=[
                 self.cevap("baş taraf " * 200, ses=True),   # 12.11: A/C «neredeyse boş» denetimi altyazıyla kıyaslar
                 self.cevap(parts=False)]) as ac:
            metin = dokum.metinleri_uret(self.istekci, ses, 20 * 60, self.klasor, "C")
        self.assertEqual(metin.strip(), ("baş taraf " * 200).strip())
        self.assertEqual(ac.call_count, 2)                      # boş parça bölünüp yeniden istenmedi
        self.assertEqual((self.klasor / "C_01.txt").read_text(encoding="utf-8").strip(), "")

    def b_son_parca_recitation(self, zikir_baslangic_dk):
        # 40 dk kayıt, B 3 parça; ilk ikisi önbellekte, son parçada (1600–2400 sn) bütün modeller RECITATION döner
        (self.klasor / "A_tam.txt").write_text("kelime " * 1000, encoding="utf-8")
        (self.klasor / "B_00.txt").write_text("kelime " * 480, encoding="utf-8")
        (self.klasor / "B_01.txt").write_text("kelime " * 500, encoding="utf-8")
        (self.klasor / "B_plan_900.json").write_text("{}", encoding="utf-8")
        (self.klasor / "altyazi_zamanli.txt").write_text("\n".join(
            f"[00:{d:02d}:00] " + "soz " * (60 if d < zikir_baslangic_dk else 5) for d in range(40)),
            encoding="utf-8")
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")

        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(b"parca")

        with patch.object(dokum, "parcala", side_effect=parcala), \
             patch.object(dokum.urllib.request, "urlopen",
                          side_effect=lambda *a, **k: self.cevap(finish="RECITATION", parts=False)):
            return dokum.metinleri_uret(self.istekci, ses, 40 * 60, self.klasor, "B", 1000)

    def test_b_zikir_kuyrugunda_recitation_zikir_yazilir(self):
        metin = self.b_son_parca_recitation(zikir_baslangic_dk=27)
        self.assertTrue(metin.endswith("[zikir]"))
        self.assertEqual((self.klasor / "B_02.txt").read_text(encoding="utf-8").strip(), "[zikir]")

    def test_b_konusma_varken_recitation_hata_kalir(self):
        with self.assertRaisesRegex(RuntimeError, "kullanılabilir model kalmadı"):
            self.b_son_parca_recitation(zikir_baslangic_dk=40)
        self.assertFalse((self.klasor / "B_02.txt").exists())

    def test_konusma_seyrek_olcutu(self):
        zaman = [(d * 60, 60 if d < 30 else 20) for d in range(40)]
        self.assertTrue(dokum.konusma_seyrek(zaman, 2400, 1800, 600))      # zikir kuyruğu
        self.assertFalse(dokum.konusma_seyrek(zaman, 2400, 600, 600))      # konuşma
        self.assertFalse(dokum.konusma_seyrek([], 2400, 1800, 600))        # altyazı yok → karar verilmez

    def test_a_onceden_bolunmus_parca_butun_istenmez(self):
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")
        (self.klasor / "A_00a.txt").write_text("ilk yarı\n", encoding="utf-8")

        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(f"{bas}-{uzunluk}".encode())

        with patch.object(dokum, "parcala", side_effect=parcala) as kes, \
             patch.object(dokum.urllib.request, "urlopen", side_effect=[
                 self.cevap("ikinci yarı", ses=True)]) as ac:
            metin = dokum.metinleri_uret(self.istekci, ses, 600, self.klasor, "A")
        self.assertEqual(metin, "ilk yarı ikinci yarı")
        self.assertEqual([c.args[2:] for c in kes.call_args_list], [(300, 300)])
        self.assertEqual(ac.call_count, 1)

    def test_a_ikinci_bolunme_de_max_tokens_ise_hata(self):
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"ses")
        def parcala(_, hedef, bas, uzunluk):
            hedef.write_bytes(b"parca")
        with patch.object(dokum, "parcala", side_effect=parcala), \
             patch.object(dokum.urllib.request, "urlopen", side_effect=[
                 self.cevap(finish="MAX_TOKENS", ses=True) for _ in range(3)]):
            with self.assertRaisesRegex(RuntimeError, "iki kez bölündükten sonra MAX_TOKENS"):
                dokum.metinleri_uret(self.istekci, ses, 600, self.klasor, "A")

    def hakem_verisi(self, adet):
        kelimeler = [f"kelime{i}" for i in range(adet + 2)]
        uzlasi = " ".join(kelimeler)
        (self.klasor / "A.txt").write_text(uzlasi, encoding="utf-8")
        (self.klasor / "A_tam.txt").write_text(uzlasi, encoding="utf-8")
        farklar = [{"sira": i, "a_sira": i, "once": "", "A": kelimeler[i],
                    "B": f"baska{i}", "C": f"ucuncu{i}"} for i in range(adet)]
        ses = self.klasor / "ses.m4a"
        ses.write_bytes(b"sahte kaynak")
        return ses, uzlasi, farklar

    def test_hakem_uc_fark_tek_istek_alti_parca(self):
        ses, uzlasi, farklar = self.hakem_verisi(3)
        govdeler = []

        def sahte(req, timeout):
            govde = json.loads(req.data)
            govdeler.append(govde)
            self.assertLess(timeout, 300)
            return self.cevap(json.dumps([
                {"kimlik": str(i), "secim": 1, "duyulan": f"kelime{i}", "emin": .9}
                for i in range(3)]))

        def kes(_, hedef, bas, uzunluk):
            self.assertGreater(uzunluk, 0)
            self.assertLessEqual(uzunluk, 30)
            hedef.write_bytes(f"{bas}:{uzunluk}".encode())

        with patch.object(dokum, "parcala", side_effect=kes) as parcala, \
             patch.object(dokum.urllib.request, "urlopen", side_effect=sahte) as ac:
            sonuc = dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
        self.assertEqual(ac.call_count, 2)                      # iki ayrı hakem; ses bir kez kesilir
        self.assertEqual(parcala.call_count, 3)
        self.assertEqual([c.args[2] for c in parcala.call_args_list], [0, 9, 33])
        parcalar = govdeler[0]["contents"][0]["parts"]
        self.assertEqual(len(parcalar), 6)
        self.assertEqual([list(p) for p in parcalar],
                         [["text"], ["inline_data"]] * 3)
        self.assertTrue(all("KESİT" in p["text"] for p in parcalar[::2]))
        self.assertTrue(all(p["inline_data"]["mime_type"] == "audio/mp3"
                            for p in parcalar[1::2]))
        self.assertEqual([sonuc[str(i)]["karar"] for i in range(3)],
                         [f"kelime{i}" for i in range(3)])

    def test_hakem_otuz_fark_gruplara_bolunur(self):
        ses, uzlasi, farklar = self.hakem_verisi(30)
        boyutlar = []

        def sahte(req, timeout):
            parcalar = json.loads(req.data)["contents"][0]["parts"]
            boyutlar.append((sum("text" in p for p in parcalar),
                             sum("inline_data" in p for p in parcalar)))
            kimlikler = [p["text"].split("KESİT ", 1)[1].split(":", 1)[0]
                         for p in parcalar if "text" in p]
            return self.cevap(json.dumps([{"kimlik": k, "secim": 1, "emin": .9}
                                          for k in kimlikler]))

        with patch.object(dokum, "parcala", side_effect=lambda _, hedef, bas, uzunluk:
                          hedef.write_bytes(b"kesit")), \
             patch.object(dokum.urllib.request, "urlopen", side_effect=sahte) as ac:
            sonuc = dokum.hakemlik(self.istekci, ses, 1200, self.klasor, uzlasi, farklar)
        g = dokum.HAKEM_GRUP
        beklenen = [(g, g)] * (30 // g) + ([(30 % g, 30 % g)] if 30 % g else [])
        beklenen = [b for b in beklenen for _ in range(2)]      # her grup iki hakeme gider
        self.assertEqual(ac.call_count, len(beklenen))
        self.assertEqual(boyutlar, beklenen)
        self.assertEqual(len(sonuc), 30)

    def test_hakem_basarisiz_bolum_devam_eder(self):
        veri = self.klasor / "veri"
        veri.mkdir()
        kok = self.klasor / "kok"
        kok.mkdir()
        (kok / "envanter.json").write_text('{"1":{"video":"sahte"}}', encoding="utf-8")
        fark = {"sira": 1, "a_sira": 1, "once": "alpha", "A": "beta",
                "B": "delta", "C": "epsilon"}

        def metin(_, ses, sure, klasor, harf, *args):
            deger = {"A": "alpha beta gamma", "B": "alpha delta gamma",
                     "C": "alpha epsilon gamma"}[harf]
            (klasor / f"{harf}.txt").write_text(deger, encoding="utf-8")
            return deger

        with patch.object(dokum, "VERI", veri), patch.object(dokum, "KOK", kok), \
             patch.object(dokum, "ses_ve_sure", return_value=(self.klasor / "ses.m4a", 100)), \
             patch.object(dokum, "metinleri_uret", side_effect=metin), \
             patch.object(dokum, "oyla", return_value=("alpha beta gamma", [fark],
                          {"fark": 1, "A": 0, "B": 0, "altyazi": 0, "cozulmedi": 1})), \
             patch.object(dokum, "parcala", side_effect=lambda _, hedef, bas, uzunluk:
                          hedef.write_bytes(b"kesit")), \
             patch.object(dokum.urllib.request, "urlopen",
                          side_effect=lambda *a, **k: self.cevap("geçersiz")) as ac, \
             patch.object(dokum, "durum_yaz") as durum:
            dokum.bolum_isle(1, sakla=True)
        bolum = veri / "1"
        self.assertEqual(ac.call_count, len(dokum.HAKEM_MODELLERI))   # her hakem modeli bir kez geçersiz yanıt
        self.assertEqual(json.loads((bolum / "hakem.json").read_text(encoding="utf-8"))["_durum"],
                         "yapilamadi")
        self.assertIn("⟦?beta|delta⟧", (bolum / "uzlasi_son.txt").read_text(encoding="utf-8"))
        durum.assert_called_once()
        self.assertEqual(durum.call_args.args[1], "tamam")

    def test_hakem_model_sayac_sirasi(self):
        sayac = {"gemini-3.1-flash-lite": 4, "gemini-3-flash-preview": 2,
                 "gemini-3.8-flash": 2, "gemini-3.5-flash": 9, "gemini-3.5-flash-lite": 6}
        with patch.object(dokum.kota, "sayilar", return_value=sayac), \
             patch.object(dokum.kota, "tavan", return_value=20):
            self.assertEqual(dokum.hakem_model_sirasi(),
                             ["gemini-3-flash-preview", "gemini-3.8-flash",
                              "gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash"])

    def test_hakem_a_parca_zamanlari(self):
        (self.klasor / "A.txt").write_text("bir iki üç dört", encoding="utf-8")
        (self.klasor / "A_00.txt").write_text("bir iki", encoding="utf-8")
        (self.klasor / "A_01.txt").write_text("üç dört", encoding="utf-8")
        zamanlar, esleme = dokum.hakem_zamanlari(self.klasor, 6000, "bir iki üç dört")
        self.assertEqual(zamanlar, [0, 1500, 3000, 4500])
        self.assertEqual(esleme[2], 2)

    def test_hakem_kota_ayni_calismada_tekrar_sormaz(self):
        ses, uzlasi, farklar = self.hakem_verisi(1)
        with patch.object(dokum, "parcala", side_effect=lambda _, hedef, bas, uzunluk:
                          hedef.write_bytes(b"kesit")), \
             patch.object(self.istekci, "sor", side_effect=dokum.KotaDoldu("günlük sınır")) as sor:
            ilk = dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
            ikinci = dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
        self.assertEqual(sor.call_count, 1)
        self.assertEqual(ilk["_durum"], "yapilamadi")
        self.assertEqual(ikinci["_durum"], "yapilamadi")
        with patch.object(dokum.Istekci, "_calisma_hakem_kota_doldu", False), \
             patch.object(dokum, "parcala", side_effect=lambda _, hedef, bas, uzunluk:
                          hedef.write_bytes(b"kesit")), \
             patch.object(dokum.urllib.request, "urlopen", side_effect=lambda *a, **k:
                          self.cevap('[{"kimlik":"0","secim":1,"emin":0.9}]')) as ac:
            yeni = dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
        self.assertEqual(ac.call_count, 2)
        self.assertNotIn("_durum", yeni)
        self.assertEqual(yeni["0"]["karar"], "kelime0")

    def hakem_secimleri(self, secimler):
        """Sırayla bu seçimleri veren hakemlerle tek kesitlik hakemlik; (sonuç, istek sayısı, istekte geçen modeller)."""
        ses, uzlasi, farklar = self.hakem_verisi(1)
        kalan = list(secimler)
        modeller = []

        def sahte(req, timeout):
            modeller.append(req.full_url.split("/models/")[1].split(":")[0])
            return self.cevap(json.dumps([{"kimlik": "0", "secim": kalan.pop(0), "emin": .9}]))

        with patch.object(dokum, "parcala", side_effect=lambda _, hedef, bas, uzunluk:
                          hedef.write_bytes(b"kesit")),              patch.object(dokum.urllib.request, "urlopen", side_effect=sahte) as ac:
            sonuc = dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
            ilk = ac.call_count
            dokum.hakemlik(self.istekci, ses, 120, self.klasor, uzlasi, farklar)
        return sonuc, ilk, ac.call_count, modeller

    def test_hakem_iki_ayrisirsa_ucuncu_belirler(self):
        sonuc, ilk, toplam, modeller = self.hakem_secimleri([1, 2, 1])
        self.assertEqual(ilk, 3)
        self.assertEqual(len(set(modeller)), 3)                 # üç ayrı model
        self.assertEqual(sonuc["0"]["karar"], "kelime0")        # iki oy A'da
        self.assertEqual([o["oy"] for o in sonuc["0"]["oylar"]], ["kelime0", "baska0", "kelime0"])
        self.assertEqual(toplam, 3)                             # karar verilen kesit yeniden sorulmaz

    def test_hakem_ucu_de_ayriysa_karar_yok(self):
        sonuc, ilk, toplam, _ = self.hakem_secimleri([1, 2, 3])
        self.assertEqual(ilk, 3)
        self.assertIsNone(sonuc["0"]["karar"])
        self.assertEqual(toplam, 3)                             # üç oy alındı: sonraki çalışmada yeniden sorulmaz

    def test_hakem_sohbet_tavani_dolunca_kok_kurali(self):
        with patch.object(dokum, "HAKEM_SOHBET_TAVANI", 2):
            sonuc, ilk, toplam, _ = self.hakem_secimleri([1, 2, 1])
        self.assertEqual(ilk, 2)                                # üçüncü oy bu çalıştırmada sorulmadı
        self.assertIsNone(sonuc["0"]["karar"])
        self.assertIn("HakemTavani", sonuc["sebep"])
        self.assertEqual(toplam, 3)                             # sonraki çalıştırma eksik oyu tamamlar

    def test_butun_modeller_503_ise_yogunluk_hata_sayilmaz(self):
        def sahte(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 503, "yoğun", {}, io.BytesIO("yoğun".encode()))

        with patch.object(dokum.urllib.request, "urlopen", side_effect=sahte):
            with self.assertRaises(dokum.Yogunluk):
                self.istekci.sor(None, "A-00", ["m1"], None)
        self.assertTrue(issubclass(dokum.Yogunluk, dokum.KotaDoldu))
        # 16.10 / 127 B-02: biri 503, öbürü kotada → yine yoğunluk (hata değil)
        self.istekci.kota_kapali.add("m2")
        with patch.object(dokum.urllib.request, "urlopen", side_effect=sahte):
            with self.assertRaises(dokum.Yogunluk):
                self.istekci.sor(None, "B-02", ["m1", "m2"], "istem")
        with patch.object(dokum, "DURUM", self.klasor / "durum.json"):
            dokum.durum_yaz(7, "kota", dokum.Yogunluk("yoğun"))
            self.assertEqual(dokum.oku_json(self.klasor / "durum.json")["7"].get("hata_sayisi", 0), 0)
            dokum.durum_yaz(7, "hata", RuntimeError("gerçek"))
            self.assertEqual(dokum.oku_json(self.klasor / "durum.json")["7"]["hata_sayisi"], 1)

    def test_hakem_tek_oy_karar_degildir(self):
        self.assertIsNone(dokum.hakem_karari([{"model": "a", "oy": "x"}]))
        self.assertIsNone(dokum.hakem_karari([{"model": "a", "oy": "x"}, {"model": "b", "oy": None}]))
        self.assertEqual(dokum.hakem_karari([{"model": "a", "oy": "x"}, {"model": "b", "oy": "y"},
                                             {"model": "c", "oy": "y"}]), "y")

    def red_yaz(self, ad, metin, adet):
        red = self.klasor / "_red"
        red.mkdir(exist_ok=True)
        for i in range(adet):
            (red / f"{ad}_{i:02d}.txt").write_text("# neden\n" + metin, encoding="utf-8")
        return red

    def test_red_uzlasisi_gercek_yineleme_ve_olculu_tasma(self):
        # 143/B-01: beş denemede de aynı duâ tam 5 kez; 145/B-03: altı denemede sınırın %1–8 üstü
        dua = "Önce konuştu. " + "Dünyanın fitnesinden muhafaza eyle ya Rab. " * 5 + "Sonra sürdü."
        red = self.red_yaz("B_01", dua, 2)
        self.assertTrue(dokum.red_uzlasisi(red, "B_01", dua, "aynı cümle art arda 5 kez", 10**9))
        tasan = "kelime " * 1350
        self.red_yaz("B_03", tasan, 2)
        self.assertTrue(dokum.red_uzlasisi(red, "B_03", tasan, "çok: 1350 sözcük > 1292", 1292))

    def test_red_uzlasisi_donguyu_ve_tek_denemeyi_gecirmez(self):
        dongu = "Bir cümle söyledi. " + "Aynı söz yine geldi. " * 40
        red = self.red_yaz("B_00", dongu, 3)
        self.assertFalse(dokum.red_uzlasisi(red, "B_00", dongu, "aynı cümle art arda 5 kez", 10**9))
        uzun = "kelime " * 2000
        self.red_yaz("B_01", uzun, 3)
        self.assertFalse(dokum.red_uzlasisi(red, "B_01", uzun, "çok: 2000 sözcük > 1000", 1000))    # sınırın iki katı
        self.assertFalse(dokum.red_uzlasisi(red, "B_01", uzun, "az: 10 sözcük < 100", 1000))
        self.red_yaz("B_02", uzun, 1)
        self.assertFalse(dokum.red_uzlasisi(red, "B_02", uzun, "çok: 2000 sözcük > 1900", 1900))    # tek önceki ret

    def test_zikir_estegfirullah_yazimi(self):
        metin = "Konuşma bitti. " + "Esteğfirullah el-Azîm. " * 12
        self.assertIsNone(dokum.cokus_nedeni(metin, len(dokum.words(metin))))


if __name__ == "__main__":
    unittest.main(verbosity=2)
