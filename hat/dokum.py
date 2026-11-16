"""Gemini ile bağımsız A/B/C ses dökümü, oylama ve sesli hakem."""

from __future__ import annotations

import argparse
import base64
import math
from datetime import datetime
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request

from ortak import KOK, VERI, DURUM, ek_mi, gunluk, oku_json, simdi, yaz_json, yaz_metin
import kota

TRANSKRIPT = "gemini-3.5-transcribe"
# 14.10.2026: gemini-3.5-flash-lite ücretsiz katmanda açık (13.10 metin, 14.10 ses+JSON hakem isteğiyle ölçüldü);
# kendi günlük kotası var — B ve hakem için beşinci model.
METIN_MODELLERI = ["gemini-3.8-flash", "gemini-3.5-flash",
                  "gemini-3-flash-preview", "gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]
HAKEM_MODELLERI = ["gemini-3.1-flash-lite", "gemini-3-flash-preview",
                   "gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
KULLANIM_LOG = KOK / "logs" / "gemini_kullanim.log"
ISTEM = (Path(__file__).parent / "istem_ses.txt").read_text(encoding="utf-8")
_getaddrinfo = socket.getaddrinfo


def _ipv4(host, *args, **kwargs):
    adresler = _getaddrinfo(host, *args, **kwargs)
    return [a for a in adresler if a[0] == socket.AF_INET] or adresler


socket.getaddrinfo = _ipv4


class KotaDoldu(RuntimeError):
    pass


class Yogunluk(KotaDoldu):
    """Denenecek modellerin hepsi art arda HTTP 503 («high demand») verdi. 14.10.2026: tek ses modeli
    (3.5-transcribe) sabah tur başında kapanınca altı sohbet «kullanılabilir model kalmadı» diye «hata» sayıldı;
    üç hatada sohbet kalıcı atlandığı için geçici Google yoğunluğu sohbeti kaybettirebiliyordu. Kota gibi
    ele alınır: tur durur, sohbet «kota» kalır, hata sayılmaz, ertesi gün yeniden denenir."""


class HakemTavani(RuntimeError):
    """Bir sohbet bu çalıştırmada HAKEM_SOHBET_TAVANI hakem isteğini doldurdu; kalan kesitler kök kuralıyla gider."""


# A/C (ses dökümü) parçasında dakika başına en çok sözcük. Ölçüm 09.10.2026, 38 sağlam parça: ortanca 78, en çok 95;
# 147'nin A_00'ı 526 (27 dakikaya 14.480 sözcük) — çökmüş A, B'nin doğru dökümünü «az» diye reddettiriyordu.
AC_EN_COK_SOZ_DK = 200
AC_ALT_EN_AZ = 100     # altyazıda en az bu kadar sözcük varsa «neredeyse boş» denetimi çalışır
AC_ALT_ORAN = 0.25     # A/C sözcüğü altyazınınkinin bu oranının altındaysa reddedilir


class MaxTokens(RuntimeError):
    pass


class BosDokum(RuntimeError):
    """Döküm modeli hata vermeden (finishReason=STOP) boş cevap döndürdü; parça bölünerek yeniden denenir."""


class OkumaEngeli(RuntimeError):
    """Hiçbir model cevap veremedi ve en az biri finishReason=RECITATION döndü (bilinen bir metnin —
    kayıt sonundaki tilavet/zikir — okunuşu). 14. sohbet B-03, 07.10.2026."""


def anahtar_oku():
    yol = Path("C:/Users/HQ/Documents/gemini-mcp/.env")
    for satir in yol.read_text(encoding="utf-8").splitlines():
        if satir.strip().startswith("GEMINI_API_KEY="):
            return satir.split("=", 1)[1].strip().strip("\"'")
    raise RuntimeError(f"GEMINI_API_KEY bulunamadı: {yol}")


def norm(w):
    w = w.replace("İ", "i").replace("I", "ı").lower()
    w = unicodedata.normalize("NFD", w)
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    for a, b in zip("çşğöüı", "csgoui"):
        w = w.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", w)


def words(s):
    s = re.sub(r"(\[\d\d:\d\d\]\s*Lâ ilâhe illâllah\.\s*)+", " ", s)
    s = re.sub(r"\[\d\d:\d\d\]", " ", s)
    return [w for w in s.split() if norm(w)]


def sirali_ortusme(a, b):
    x, y = [norm(w) for w in words(a)], [norm(w) for w in words(b)]
    if not x:
        return 0.0
    return round(100 * sum(z.size for z in SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks()) / len(x), 2)


def _eslem(x, y):
    ops = SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
    bas, son = {}, {}
    for op, i1, i2, j1, j2 in ops:
        for i in range(i1, i2 + 1):
            if op == "equal":
                bas.setdefault(i, j1 + i - i1)
                son[i] = j1 + i - i1
            else:
                bas.setdefault(i, j1)
                son[i] = j2 if i == i2 else j1
    return ops, bas, son


def oyla(a, b, c, altyazi):
    A, B, C = words(a), words(b), words(c)
    nA, nB, nC = [[norm(w) for w in x] for x in (A, B, C)]
    alt = " " + " ".join(norm(w) for w in altyazi.split()) + " "
    ops, _, _ = _eslem(nA, nB)
    _, basC, sonC = _eslem(nA, nC)
    cikti, cozulmedi = [], []
    sayac = {"fark": 0, "A": 0, "B": 0, "altyazi": 0, "cozulmedi": 0}
    for op, i1, i2, j1, j2 in ops:
        if op == "equal":
            cikti += A[i1:i2]
            continue
        sayac["fark"] += 1
        ra, rb = " ".join(nA[i1:i2]), " ".join(nB[j1:j2])
        csec = C[basC.get(i1, 0):sonC.get(i2, len(nC))]
        rc = " ".join(norm(w) for w in csec)
        if rc == ra:
            cikti += A[i1:i2]
            sayac["A"] += 1
        elif rc == rb:
            cikti += B[j1:j2]
            sayac["B"] += 1
        else:
            ia, ib = bool(ra) and f" {ra} " in alt, bool(rb) and f" {rb} " in alt
            if ia != ib:
                cikti += A[i1:i2] if ia else B[j1:j2]
                sayac["altyazi"] += 1
            else:
                sayac["cozulmedi"] += 1
                cozulmedi.append({"sira": len(cikti), "a_sira": i1,
                                  "once": " ".join(A[max(0, i1-6):i1]),
                                  "A": " ".join(A[i1:i2]), "B": " ".join(B[j1:j2]),
                                  "C": " ".join(csec)})
                cikti += A[i1:i2]
    return " ".join(cikti), cozulmedi, sayac


STOP = {norm(w) for w in "ya yani bu o e ve de da ki bir şey şu dedim dedi diyor ben sen biz öyle böyle şöyle var vardı mı mi".split()}


def kok(s):
    return [w[:3] for w in (norm(x) for x in s.split()) if len(w) > 2 and w not in STOP]


def son_karar(x, hakem):
    karar = hakem.get(str(x["sira"]), {}).get("karar")
    if karar:
        return karar, False
    if x["C"] and kok(x["A"]) == kok(x["C"]):
        return x["A"], False
    if x["B"] and x["C"] and kok(x["B"]) == kok(x["C"]):
        return x["B"], False
    if kok(x["A"]) == kok(x["B"]):
        return x["A"], False
    return f"⟦?{x['A']}|{x['B']}⟧", True


def uzlasi_son_uret(klasor):
    """Önbellekteki uzlaşı ve hakem kararlarını ağ isteği olmadan birleştir."""
    cozum = klasor / "cozulmedi.json"
    if not cozum.exists():
        cozum = klasor / "uzlasi.txt.cozulmedi.json"
    hakem = klasor / "hakem.json"
    if not hakem.exists():
        hakem = klasor / "hakem2.json"
    metin = (klasor / "uzlasi.txt").read_text(encoding="utf-8").split()
    kararsiz = 0
    for x in sorted(oku_json(cozum, []), key=lambda x: -x["sira"]):
        karar, belirsiz = son_karar(x, oku_json(hakem))
        kararsiz += belirsiz
        metin[x["sira"]:x["sira"]+len(x["A"].split())] = [karar]
    yaz_metin(klasor / "uzlasi_son.txt", " ".join(metin) + "\n")
    return kararsiz


ISARETLI = re.compile(r"\[(zikir|sessizlik|ilahi|müzik|muzik|dua)[^\]]*\]", re.I)


# Zikir / istiğfar / salavat kalıpları. Dar tutuldu: içinde «Allah» geçen sıradan cümle («Allah razı olsun.») zikir cümlesi DEĞİLDİR.
ZIKIR_KALIP = re.compile(r"est[ae][gğ]f|tübtü|illall?ah|il[aâ]he|all[aâ]h[uü]mme|salli|sellim|s[uü]bh[aâ]n|hasb[uü]n|l[aâ] havle", re.I)
ZIKIR_TEK = re.compile(r"^(?:\W*(?:all[aâ]h|h[uû]|hayy?|hakk?|y[aâ])\W*)+$", re.I)


def zikir_cumlesi(cumle):
    return bool(ZIKIR_KALIP.search(cumle) or ZIKIR_TEK.match(cumle))


def cokus_nedeni(metin, a_kelime, a_alt=None, a_ust=None):
    """B dökümü çökmüş mü (özet/eksik ya da uzayıp tekrara düşmüş)? Geçerliyse None, değilse nedeni.

    a_kelime: aynı aralık için A'dan kestirilen sözcük sayısı. a_alt / a_ust verilirse alt ve üst sınır
    onlardan hesaplanır (bkz. b_olcutler); verilmezse ikisi de a_kelime'dir."""
    if not a_kelime:
        return "beklenen sözcük sayısı yok"
    n = len(words(metin))
    alt = .70 * (a_kelime if a_alt is None else a_alt)
    ust = 1.40 * (a_kelime if a_ust is None else a_ust)
    if n < alt:
        return f"az: {n} sözcük < {alt:.0f}"
    ham = [x for x in re.split(r"(?<=[.!?])\s+", metin) if x.strip()]
    cumleler = [norm(x) for x in ham]
    # Kayıt zikirle bitiyorsa aynı zikir cümlesi GERÇEKTEN art arda söylenir (09.10.2026: 24'ün son parçası «aynı cümle art arda
    # 5 kez», 14'ünki «çok» diye reddediliyordu; döküm doğruydu). Zikir tekrarı çöküş sayılmaz, üst sınır sayımına bir kez girer.
    zikir = [bool(c) and zikir_cumlesi(h) for h, c in zip(ham, cumleler)]
    tekrar = sum(len(words(ham[i])) for i in range(1, len(ham))
                 if zikir[i] and cumleler[i] == cumleler[i-1])
    if n - tekrar > ust:
        return f"çok: {n - tekrar} sözcük > {ust:.0f}"
    if any(cumleler[i] and not zikir[i] and len(set(cumleler[i:i+5])) == 1
           for i in range(max(0, len(cumleler)-4))):
        return "aynı cümle art arda 5 kez"
    return None


UZLASI_EN_AZ = 2            # şimdiki döküm + en az bu kadar önceki ret uzlaşıyorsa söylenen kayıttadır
UZLASI_SOZ_PAYI = .10       # uzlaşan dökümlerin sözcük sayısı farkı
UZLASI_TASMA = 1.30         # «çok» sınırını en çok bu kadar aşan döküm uzlaşıyla geçer (ölçüm: 145/B-03 altı denemede 1,01–1,08)
UZLASI_EN_COK_TEKRAR = 8    # art arda bundan çok yineleme uzlaşıyla da geçmez


def en_uzun_tekrar(metin):
    """Zikir olmayan aynı cümlenin art arda en çok kaç kez yinelendiği."""
    ham = [x for x in re.split(r"(?<=[.!?])\s+", metin) if x.strip()]
    en, seri = 0, 0
    for i, cumle in enumerate(ham):
        c = norm(cumle)
        seri = seri + 1 if i and c and c == norm(ham[i-1]) and not zikir_cumlesi(cumle) else 1
        en = max(en, seri)
    return en


def red_uzlasisi(red, ad, metin, neden, sinir):
    """Reddedilecek döküm, aynı parçanın daha önce reddedilmiş dökümleriyle aynı şeyi söylüyor mu?

    11.10.2026: 143/B-01 beş denemede de «Dünyanın fitnesinden muhafaza eyle ya Rab.» cümlesini tam 5 kez, 145/B-03 altı
    denemede 1306–1396 sözcük (sınır 1292) verdi; ikisi iki gün üst üste «kullanılabilir model kalmadı» diye düştü.
    Döngüye giren model her denemede aynı sayıda yinelemez, sınırı da ölçülü aşmaz: bağımsız denemeler uzlaşıyorsa
    söylenen kayıttadır. «az» uzlaşıyla geçmez (özetleyen modeller de birbirini tutar)."""
    if neden.startswith("az") or not red.is_dir():
        return False
    n = len(words(metin))
    onceki = [p.read_text(encoding="utf-8").partition("\n")[2] for p in red.glob(ad + "_*.txt")]
    yakin = [m for m in onceki if abs(len(words(m)) - n) <= UZLASI_SOZ_PAYI * n]
    if len(yakin) < UZLASI_EN_AZ:
        return False
    kez = en_uzun_tekrar(metin)
    if neden.startswith("çok"):
        return n <= UZLASI_TASMA * sinir and kez < 5
    return kez <= UZLASI_EN_COK_TEKRAR and sum(en_uzun_tekrar(m) == kez for m in yakin) >= UZLASI_EN_AZ


def cokuyor(metin, a_kelime):
    return cokus_nedeni(metin, a_kelime) is not None


def ses_zaman_asimi(parca_suresi_sn):
    return 180 + 8 * parca_suresi_sn / 60


def hata_ayristir(ayrinti):
    try:
        hata = json.loads(ayrinti).get("error", {})
        if not isinstance(hata, dict):
            return [], None, ayrinti
    except (ValueError, AttributeError):
        return [], None, ayrinti
    ihlaller = []
    retry_delay = None
    detaylar = hata.get("details", [])
    for detay in detaylar if isinstance(detaylar, list) else []:
        if not isinstance(detay, dict):
            continue
        ihlal_listesi = detay.get("violations", [])
        for ihlal in ihlal_listesi if isinstance(ihlal_listesi, list) else []:
            if isinstance(ihlal, dict):
                ihlaller.append({alan: ihlal.get(alan) for alan in
                                 ("quotaId", "quotaValue", "quotaMetric")})
        if retry_delay is None:
            retry_delay = detay.get("retryDelay")
    return ihlaller, retry_delay, str(hata.get("message", ""))


def gunluk_429(ayrinti, ihlaller=None):
    if ihlaller is None:
        ihlaller, _, mesaj = hata_ayristir(ayrinti)
    else:
        _, _, mesaj = hata_ayristir(ayrinti)
    if ihlaller:
        kimlikler = [ihlal.get("quotaId") for ihlal in ihlaller]
        if any(kimlikler):
            return all(kimlik and "PerDay" in str(kimlik) for kimlik in kimlikler)
    return "PerDay" in mesaj


def yeniden_deneme_suresi(ayrinti):
    eslesme = re.search(r'"retryDelay"\s*:\s*"([\d.]+)s"', ayrinti, re.I)
    if not eslesme:
        eslesme = re.search(r"Please retry in\s+([\d.]+)\s*s", ayrinti, re.I)
    return float(eslesme.group(1)) if eslesme else 60.0


class Istekci:
    _calisma_kapali = set()
    _calisma_kota_kapali = set()
    _calisma_ardisik_503 = {}
    _calisma_son_ses = {}
    _calisma_thinking_kapali = set()
    _calisma_hakem_kota_doldu = False

    def __init__(self, n, klasor):
        self.n, self.klasor = n, klasor
        self.key = anahtar_oku()
        self.kapali = self._calisma_kapali
        self.kota_kapali = self._calisma_kota_kapali
        self.ardisik_503 = self._calisma_ardisik_503
        self.son_ses = self._calisma_son_ses
        self.thinking_kapali = self._calisma_thinking_kapali
        self.kullanim_yolu = klasor / "istekler.json"
        self.kullanim = oku_json(self.kullanim_yolu, [])

    def _kaydet(self, model, adim, usage, hata=None, finish_reason=None, beklemeler=None,
                ihlaller=None, retry_delay=None):
        satir = {"tarih": simdi(), "model": model, "adim": adim,
                 "usageMetadata": usage, "hata": hata, "finishReason": finish_reason}
        if ihlaller is not None:
            satir["ihlaller"] = ihlaller
            satir["retryDelay"] = retry_delay
        if beklemeler:
            satir["beklemeler"] = beklemeler
        self.kullanim.append(satir)
        yaz_json(self.kullanim_yolu, self.kullanim)
        satir = (f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\tREST\t{model}"
                 f"\tdokum-{self.n}-{adim}\t{json.dumps(usage, ensure_ascii=False)}\n")
        try:
            KULLANIM_LOG.parent.mkdir(parents=True, exist_ok=True)
            with KULLANIM_LOG.open("a", encoding="utf-8") as f:
                f.write(satir)
        except PermissionError:
            yedek = KOK / "logs" / "gemini_kullanim.log"
            yedek.parent.mkdir(parents=True, exist_ok=True)
            with yedek.open("a", encoding="utf-8") as f:
                f.write(satir)

    def sor(self, ses, adim, modeller, istem=None, json_cevap=False, dogrula=None,
            parca_suresi_sn=None, icerik_parcalari=None):
        parcalar = list(icerik_parcalari) if icerik_parcalari is not None else []
        if ses is not None:
            parcalar.append({"inline_data": {"mime_type": "audio/mp3",
                            "data": base64.b64encode(ses.read_bytes()).decode("ascii")}})
        if istem is not None:
            parcalar.append({"text": istem})
        ses_var = ses is not None or any("inline_data" in p for p in parcalar)
        body = {"contents": [{"parts": parcalar}]}
        if istem is not None or json_cevap or icerik_parcalari is not None:
            body["generationConfig"] = {"temperature": 0.0,
                                         "maxOutputTokens": 65536}
            if json_cevap:
                body["generationConfig"]["responseMimeType"] = "application/json"
        kota_engeli = False
        istek_atildi = False
        okuma_engeli = False
        for model in modeller:
            if model in self.kapali:
                kota_engeli |= model in self.kota_kapali
                continue
            son_503 = False
            deneme = 0
            dakika_429 = 0
            teyit_sirada = False
            thinking_yeniden = False
            while True:
                beklemeler = []
                bu_teyit = teyit_sirada
                teyit_sirada = False
                if not kota.izin(model, teyit=bu_teyit):
                    self.kapali.add(model)
                    self.kota_kapali.add(model)
                    kota_engeli = True
                    son_503 = False
                    break
                if ses_var and parca_suresi_sn is not None:
                    onceki = self.son_ses.get(model)
                    sinir = kota.girdi_token_dk(model)
                    if onceki is not None and sinir:
                        onceki_zaman, onceki_token = onceki
                        beklenecek = max(0, onceki_token / sinir * 60 -
                                         (time.monotonic() - onceki_zaman) + 5)
                        if beklenecek:
                            time.sleep(beklenecek)
                            beklemeler.append({"neden": "ses_token_araligi", "saniye": beklenecek})
                    self.son_ses[model] = (time.monotonic(), parca_suresi_sn * 25)
                config = body.get("generationConfig", {}).copy()
                if config and model not in self.thinking_kapali:
                    if model.startswith("gemini-3"):
                        config["thinkingConfig"] = {"thinkingLevel": "low"}
                    elif model.startswith("gemini-2"):
                        config["thinkingConfig"] = {"thinkingBudget": 0}
                istek_body = dict(body)
                if config:
                    istek_body["generationConfig"] = config
                veri = json.dumps(istek_body).encode("utf-8")
                istek_atildi = True
                try:
                    req = urllib.request.Request(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.key}",
                        data=veri, headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=(ses_zaman_asimi(parca_suresi_sn)
                                                             if ses_var and parca_suresi_sn is not None
                                                             else 180)) as resp:
                        son_503 = False
                        cevap = json.load(resp)
                    usage = cevap.get("usageMetadata", {}) if isinstance(cevap, dict) else {}
                    if ses_var and parca_suresi_sn is not None:
                        token = usage.get("promptTokenCount")
                        if isinstance(token, (int, float)) and token > 0:
                            onceki_zaman, _ = self.son_ses[model]
                            self.son_ses[model] = (onceki_zaman, token)
                    aday = None
                    try:
                        aday = cevap["candidates"][0]
                        finish_reason = aday.get("finishReason")
                        if finish_reason in {"SAFETY", "RECITATION", "MAX_TOKENS"}:
                            raise ValueError(f"finishReason={finish_reason}")
                        parts = aday["content"]["parts"]
                        metin = "".join((p.get("audioTranscription") or {}).get("text", "")
                                        if istem is None and icerik_parcalari is None else p.get("text", "")
                                        for p in parts if not p.get("thought"))
                        if not metin.strip():
                            raise ValueError("boş döküm veya cevap")
                        sonuc = json.loads(metin) if json_cevap else metin
                        if dogrula and not dogrula(sonuc):
                            raise ValueError("geçersiz yanıt")
                    except (KeyError, IndexError, TypeError, AttributeError,
                            ValueError, json.JSONDecodeError) as e:
                        finish_reason = aday.get("finishReason") if isinstance(aday, dict) else None
                        okuma_engeli = okuma_engeli or finish_reason == "RECITATION"
                        self._kaydet(model, adim, usage, str(e), finish_reason, beklemeler)
                        if finish_reason == "MAX_TOKENS" and adim.startswith(("A-", "C-")):
                            raise MaxTokens(f"{adim}: finishReason=MAX_TOKENS") from e
                        if (finish_reason == "STOP" and adim.startswith(("A-", "C-"))
                                and (isinstance(e, KeyError) or "boş döküm" in str(e))):
                            # 18. sohbet (05–06.10.2026): 17 dakikalık konuşma parçasına iki gün üst üste boş cevap
                            raise BosDokum(f"{adim}: model boş döküm döndürdü") from e
                        print(f"{self.n} {adim} {model}: geçersiz yanıt ({e}), sıradaki model", flush=True)
                        break
                    self._kaydet(model, adim, usage, finish_reason=finish_reason,
                                 beklemeler=beklemeler)
                    self.ardisik_503[model] = 0
                    return model, sonuc
                except json.JSONDecodeError as e:
                    self._kaydet(model, adim, {}, f"geçersiz JSON yanıtı: {e}", beklemeler=beklemeler)
                    print(f"{self.n} {adim} {model}: geçersiz JSON, sıradaki model", flush=True)
                    break
                except urllib.error.HTTPError as e:
                    ayrinti = e.read().decode("utf-8", errors="replace")
                    ihlaller, retry_delay, _ = hata_ayristir(ayrinti)
                    self._kaydet(model, adim, {}, f"HTTP {e.code}: {ayrinti[:5000]}",
                                 beklemeler=beklemeler, ihlaller=ihlaller,
                                 retry_delay=retry_delay)
                    print(f"{self.n} {adim} {model}: HTTP {e.code} {ayrinti[:160]}", flush=True)
                    son_503 = e.code == 503
                    if e.code == 400 and "thinkingConfig" in config and not thinking_yeniden and (
                            "INVALID_ARGUMENT" in ayrinti):
                        self.thinking_kapali.add(model)
                        thinking_yeniden = True
                        continue
                    if e.code == 429:
                        kota.token_ihlallerini_kaydet(model, ihlaller)
                    if e.code == 429 and gunluk_429(ayrinti, ihlaller):
                        if not bu_teyit:
                            self.kullanim[-1].setdefault("beklemeler", []).append(
                                {"neden": "gunluk_429_teyit", "saniye": 65})
                            yaz_json(self.kullanim_yolu, self.kullanim)
                            time.sleep(65)
                            teyit_sirada = True
                            continue
                        kota.doldur(model)
                        self.kapali.add(model)
                        self.kota_kapali.add(model)
                        kota_engeli = True
                        if model == TRANSKRIPT:
                            raise KotaDoldu(f"{model} günlük kota doldu") from e
                        break
                    if e.code == 429:
                        if dakika_429 < 3:
                            dakika_429 += 1
                            bekle = yeniden_deneme_suresi(ayrinti) + 5
                            self.kullanim[-1].setdefault("beklemeler", []).append(
                                {"neden": "dakikalik_429", "saniye": bekle})
                            yaz_json(self.kullanim_yolu, self.kullanim)
                            time.sleep(bekle)
                            continue
                        break
                    if e.code not in (500, 503) or deneme == 1:
                        break
                except (TimeoutError, socket.timeout, urllib.error.URLError) as e:
                    self._kaydet(model, adim, {}, f"zaman aşımı/ağ: {e}", beklemeler=beklemeler)
                    son_503 = False
                    if deneme == 1:
                        break
                deneme += 1
                if deneme < 2:
                    time.sleep(20)
            self.ardisik_503[model] = self.ardisik_503.get(model, 0) + 1 if son_503 else 0
            if self.ardisik_503[model] >= 2:
                self.kapali.add(model)
        if kota_engeli and not istek_atildi:
            raise KotaDoldu(f"{adim}: kullanılabilir modellerin günlük kotası doldu")
        if okuma_engeli:
            raise OkumaEngeli(f"{adim}: kullanılabilir model kalmadı (finishReason=RECITATION)")
        # Her model ya son denemesinde 503 verdi ya da günlük kotası doldu (16.10: 127 B-02 — 3.5-flash-lite 503, öbürleri
        # kotada — «hata» sayılmıştı): geçici durum, kota gibi ele alınır.
        if (modeller and any(self.ardisik_503.get(m, 0) >= 1 for m in modeller)
                and all(self.ardisik_503.get(m, 0) >= 1 or m in self.kota_kapali for m in modeller)):
            raise Yogunluk(f"{adim}: modeller geçici yoğun (HTTP 503) ya da kotada, sonraki çalışmada yeniden denenir")
        raise RuntimeError(f"{adim}: kullanılabilir model kalmadı")


def komut(args):
    subprocess.run(args, check=True)


def ses_ve_sure(n, klasor, video):
    ses = klasor / "ses.m4a"
    if not ses.exists():
        try:
            komut(["yt-dlp", "--js-runtimes", "node", "-f",
                   "bestaudio[ext=m4a]/bestaudio", "-o", str(ses), f"https://youtu.be/{video}"])
        except subprocess.CalledProcessError:
            # 16.11 (146/zn8YA_zEoag): bazı eski videolarda ayrı ses akışı yok, yalnız birleşik format 18 var →
            # birleşik dosyayı indir, sesi kopyala (yeniden kodlama yok), mp4'ü bırakma.
            mp4 = klasor / "birlesik.mp4"
            komut(["yt-dlp", "--js-runtimes", "node", "-f", "18/best[acodec!=none]",
                   "-o", str(mp4), f"https://youtu.be/{video}"])
            komut(["ffmpeg", "-loglevel", "error", "-y", "-i", str(mp4), "-vn", "-c:a", "copy", str(ses)])
            mp4.unlink()
    meta = oku_json(klasor / "meta.json")
    sure = meta.get("sure_sn")
    if not sure:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=noprint_wrappers=1:nokey=1", str(ses)],
                           capture_output=True, text=True, check=True)
        sure = float(r.stdout.strip())
    return ses, float(sure)


def parcala(ses, yol, bas, uzunluk):
    komut(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(bas), "-t", str(uzunluk),
           "-i", str(ses), "-ac", "1", "-ar", "16000", "-b:a", "24k", str(yol)])


def parca_plan(sure, harf):
    if sure <= 0:
        return []
    adet = max(1, math.ceil(sure / 3000))
    if harf == "B":
        adet = max(1, math.ceil(sure / 900))
        return [(sure * i / adet, sure / adet) for i in range(adet)]
    if harf == "A":
        sinirlar = [sure * i / adet for i in range(adet + 1)]
    elif adet == 1:
        sinirlar = [0.0, min(sure, sure / 2 + 7), sure]
    else:
        sinirlar = [0.0] + [sure * (i + .5) / adet for i in range(adet)] + [sure]
    return [(sinirlar[i], sinirlar[i+1] - sinirlar[i])
            for i in range(len(sinirlar)-1) if sinirlar[i+1] > sinirlar[i]]


def a_kelime_aralik(klasor, sure, bas, uzunluk, toplam):
    """B aralığına düşen A sözcüklerini parça örtüşmesine göre kestir."""
    a_plan = parca_plan(sure, "A")
    parcalar = [(aralik, klasor / ("A_tam.txt" if len(a_plan) == 1
                                   else f"A_{i:02d}.txt"))
                for i, aralik in enumerate(a_plan)]
    if not parcalar or any(not yol.is_file() for _, yol in parcalar):
        return toplam * uzunluk / sure
    return sum(len(words(yol.read_text(encoding="utf-8"))) *
               max(0, min(bas + uzunluk, a_bas + a_uz) - max(bas, a_bas)) / a_uz
               for (a_bas, a_uz), yol in parcalar)


def altyazi_zamanlari(klasor):
    """Zamanlı YouTube altyazısı → [(saniye, sözcük sayısı)]. Altyazının SÖZÜ bozuk olabilir ama ZAMANI
    güvenilirdir: konuşmanın kayıt içindeki dağılımını (sondaki zikir/sessizlik dahil) gösterir."""
    yol = klasor / "altyazi_zamanli.txt"
    if not yol.is_file():
        return []
    cikti = []
    for satir in yol.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\d+):(\d\d):(\d\d)\]\s*(.*)", satir)
        if m:
            cikti.append((int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]), len(m[4].split())))
    return cikti


def kardes_seyrek(klasor, ad, derinlik, uzunluk, sinir=15.0):
    """Üç kez bölünmüş boş parçanın (ad) kök parçasındaki öbür dilimler de seyrek mi?

    Kök = ad'ın bölünme harfleri atılmış hâli (C_01bba → C_01), süresi uzunluk * 2**derinlik. Kökün daha önce
    yazılmış bütün alt dilimlerindeki sözcükler (üst dilim dosyaları da sayılır, yani fazla sayım → temkinli)
    dakikada `sinir` sözcükten azsa True. Ölçüm 12.11.2026, bölüm 36: ~14 dakikalık kökte 35 sözcük; A da aynı
    aralıkta 39 sözcük bulmuştu. Hiç kardeş dosyası yoksa karar verilmez (False)."""
    kok = ad[:len(ad) - derinlik]
    dosyalar = [d for d in klasor.glob(f"{kok}?*.txt") if d.stem != ad]
    if not dosyalar:
        return False
    sozcuk = sum(len(words(d.read_text(encoding="utf-8"))) for d in dosyalar)
    dakika = uzunluk * (2 ** derinlik) / 60
    return dakika > 0 and sozcuk / dakika < sinir


def konusma_seyrek(zaman, sure, bas, uzunluk):
    """Altyazı zamanlarına göre bu aralıkta konuşma seyrek mi (zikir/sessizlik)? Ölçüt: aralığın altyazı
    yoğunluğu kaydın ortalamasının %70'inden az (ölçüm 07.10.2026: zikir dilimleri %10–67, konuşma %85+).
    Altyazı yoksa ya da çok kısaysa karar verilmez (False)."""
    toplam = sum(k for _, k in zaman)
    if not sure or uzunluk <= 0 or toplam < 200:
        return False
    burada = sum(k for t, k in zaman if bas <= t < bas + uzunluk)
    return burada / uzunluk < .70 * toplam / sure


def b_olcutler(klasor, sure, toplam, plan):
    """Her B parçası için (düz, alt ölçüt, üst ölçüt) — çöküş denetiminin sınırları bunlardan çıkar.

    düz  = A sözcüklerinin süreyle orantılı payı (a_kelime_aralik; konuşma kayda eşit yayılmış sayılır).
    ağır = A sözcüklerinin altyazı zamanlarına göre payı. Kayıt zikirle bitiyorsa düz pay yanıltır:
           07.10.2026'da 14/16/17/30'un zikirden önceki parçası «çok», 24'ün son parçası «az» diye üç
           modelde de reddediliyor, aynı bölümler her gün yeniden denenip kuyruğu tıkıyordu.
    alt ölçüt = min(düz, ağır); üst ölçüt = max(düz, ağır, o aralıktaki altyazı sözcükleri).
    Altyazı yoksa ya da çok seyrekse (A'nın %35'inden az sözcük) üçü de düz paydır."""
    duz = [a_kelime_aralik(klasor, sure, bas, uz, toplam) for bas, uz in plan]
    zaman = altyazi_zamanlari(klasor)
    a_plan = parca_plan(sure, "A")
    a_yol = [klasor / ("A_tam.txt" if len(a_plan) == 1 else f"A_{i:02d}.txt")
             for i in range(len(a_plan))]
    if (not toplam or sum(k for _, k in zaman) < .35 * toplam
            or any(not yol.is_file() for yol in a_yol)):
        return [(d, d, d) for d in duz]

    def say(bas, bit):
        return sum(k for t, k in zaman if bas <= t < bit)

    a_soz = [len(words(yol.read_text(encoding="utf-8"))) for yol in a_yol]
    sonuc = []
    for (bas, uz), d in zip(plan, duz):
        agir = 0.0
        for (a_bas, a_uz), n in zip(a_plan, a_soz):
            k_bas, k_bit = max(bas, a_bas), min(bas + uz, a_bas + a_uz)
            if k_bit <= k_bas:
                continue
            butun = say(a_bas, a_bas + a_uz)
            agir += (n * say(k_bas, k_bit) / butun if butun >= 50
                     else n * (k_bit - k_bas) / a_uz)
        sonuc.append((d, min(d, agir), max(d, agir, say(bas, bas + uz))))
    return sonuc


def metinleri_uret(istemci, ses, sure, klasor, harf, a_kelime=0):
    eski_b = klasor / "B_tam.txt"
    if harf == "B" and eski_b.is_file() and eski_b.stat().st_size:
        birlesik = eski_b.read_text(encoding="utf-8").strip()
        yaz_metin(klasor / "B.txt", birlesik + "\n")
        return birlesik
    plan = parca_plan(sure, harf)
    if harf == "B":
        plan_yolu = klasor / "B_plan_900.json"
        if not plan_yolu.exists() and any(klasor.glob("B_[0-9][0-9].txt")):
            adet = max(1, math.ceil(sure / 1500))
            plan = [(sure * i / adet, sure / adet) for i in range(adet)]
        elif not plan_yolu.exists():
            yaz_json(plan_yolu, {"parca_siniri_sn": 900})

    olcut = ({f"B_{i:02d}": (i, *o) for i, o in enumerate(b_olcutler(klasor, sure, a_kelime, plan))}
             if harf == "B" else {})

    def b_denetimi(ad):
        """Bu B parçasının çöküş denetimi; reddedilen dökümü nedeni ile `_red/` altına bırakır."""
        i, duz, alt, ust = olcut[ad]
        onceki = sum(len(words(p.read_text(encoding="utf-8")))
                     for p in (klasor / f"B_{j:02d}.txt" for j in range(i)) if p.is_file())
        # A'da henüz karşılığı çıkmamış sözcük (%10 pay: A ile B'nin sözcük sayımı birebir tutmaz). Döküm
        # «[zikir]» / «[sessizlik]» diyorsa az sözcük bununla açıklanır; eksik kalırsa A-B-C uzlaşısı yakalar.
        kalan = max(0.0, .90 * a_kelime - onceki - sum(o[2] for o in list(olcut.values())[i+1:]))

        def denetle(metin):
            neden = cokus_nedeni(metin, duz, min(alt, kalan) if ISARETLI.search(metin) else alt, ust)
            if neden and red_uzlasisi(klasor / "_red", ad, metin, neden, 1.40 * ust):
                print(f"{istemci.n} {ad.replace('_', '-')}: «{neden}» ama önceki denemelerle uzlaşıyor — kabul", flush=True)
                neden = None
            if neden:
                red = klasor / "_red"
                red.mkdir(exist_ok=True)
                yaz_metin(red / f"{ad}_{len(list(red.glob(ad + '_*.txt'))):02d}.txt",
                          f"# {neden}\n{metin.strip()}\n")
                print(f"{istemci.n} {ad.replace('_', '-')}: döküm reddedildi — {neden}", flush=True)
            return neden is None
        return denetle

    def parcayi_uret(bas, uzunluk, ad, hedef, derinlik=0):
        if hedef.is_file() and hedef.stat().st_size:
            return hedef.read_text(encoding="utf-8").strip()
        gecici = klasor / f"_{ad}.mp3"
        try:
            try:
                if (harf in "AC" and derinlik < 3
                        and any((klasor / f"{ad}{ek}.txt").is_file() for ek in "ab")):
                    # Önceki çalışmada bölünmüş: bütünü yeniden isteme (yine MAX_TOKENS olur, kota boşa gider)
                    raise MaxTokens(f"{ad}: önceki çalışmada bölünmüştü")
                parcala(ses, gecici, bas, uzunluk)
                model, metin = istemci.sor(
                    gecici, ad.replace("_", "-"),
                    [TRANSKRIPT] if harf in "AC" else METIN_MODELLERI,
                    None if harf in "AC" else ISTEM,
                    dogrula=b_denetimi(ad) if harf == "B" else None,
                    parca_suresi_sn=uzunluk)
                hiz = len(words(metin)) / max(1.0, uzunluk / 60)
                if harf in "AC" and hiz > AC_EN_COK_SOZ_DK:
                    # A/C çökmüş (model döngüye girip uydurmuş): B'nin doğru dökümünü «az» diye reddettirir.
                    red = klasor / "_red"
                    red.mkdir(exist_ok=True)
                    yaz_metin(red / f"{ad}_{len(list(red.glob(ad + '_*.txt'))):02d}.txt",
                              f"# çok hızlı: dakikada {hiz:.0f} sözcük\n{metin.strip()}\n")
                    print(f"{istemci.n} {ad.replace('_', '-')}: döküm reddedildi — dakikada {hiz:.0f} sözcük, bölünerek yeniden",
                          flush=True)
                    raise MaxTokens(f"{ad}: döküm çökmüş (dakikada {hiz:.0f} sözcük)")
                alt_soz = sum(k for t, k in altyazi_zamanlari(klasor) if bas <= t < bas + uzunluk)
                if harf in "AC" and alt_soz >= AC_ALT_EN_AZ and len(words(metin)) < AC_ALT_ORAN * alt_soz:
                    # 12.11.2026 (10: A-tam «Amin. Amin.», 45 dk kayıt, altyazı 1587 sözcük): A/C neredeyse boş dönerse
                    # B'nin doğru dökümü «çok» diye reddedilir ve bölüm her gün «model kalmadı» diye düşer.
                    red = klasor / "_red"
                    red.mkdir(exist_ok=True)
                    yaz_metin(red / f"{ad}_{len(list(red.glob(ad + '_*.txt'))):02d}.txt",
                              f"# çok az: {len(words(metin))} sözcük, altyazı {alt_soz}\n{metin.strip()}\n")
                    print(f"{istemci.n} {ad.replace('_', '-')}: döküm reddedildi — {len(words(metin))} sözcük, "
                          f"altyazıda {alt_soz}; bölünerek yeniden", flush=True)
                    raise BosDokum(f"{ad}: döküm neredeyse boş")
            except OkumaEngeli:
                if harf != "B" or not konusma_seyrek(altyazi_zamanlari(klasor), sure, bas, uzunluk):
                    raise
                # Kayıt sonu: zikir/tilavet. Modeller metni «bilinen metin» diye geri çeviriyor; altyazıya göre
                # konuşma da seyrek → parça «[zikir]» diye geçilir. Baştaki birkaç cümle varsa A ve C'de durur.
                print(f"{istemci.n} {ad.replace('_', '-')}: RECITATION, altyazıya göre konuşma seyrek — [zikir] yazıldı",
                      flush=True)
                metin, model = "[zikir]", "-"
            except (MaxTokens, BosDokum) as e:
                if isinstance(e, BosDokum) and konusma_seyrek(altyazi_zamanlari(klasor), sure, bas, uzunluk):
                    # Kayıt sonundaki zikir/sessizlik: döküm modeli boş döner (17: C-02b). Altyazı da o aralıkta
                    # seyrekse parça boş kabul edilir; konuşma varken boş dönerse aşağıda bölünerek yeniden denenir.
                    print(f"{istemci.n} {ad.replace('_', '-')}: boş döküm, altyazıya göre konuşma yok — boş kabul edildi",
                          flush=True)
                    metin, model = "", TRANSKRIPT
                elif (harf in "AC" and derinlik >= 3   # 12.11 (36: C-01bbb): zikir kuyruğunda model döngüye de girer (MAX_TOKENS)
                      and kardes_seyrek(klasor, ad, derinlik, uzunluk)
                      and sum(k for t, k in altyazi_zamanlari(klasor) if bas <= t < bas + uzunluk) < AC_ALT_EN_AZ):
                    # 12.11.2026 (36: C-01bba): kaydin ikinci yarisi zikir, altyazi butun kayitta seyrek oldugu icin
                    # konusma_seyrek karar veremiyor. Ayni ust parcanin obur dilimleri de neredeyse bossa bos kabul edilir.
                    print(f"{istemci.n} {ad.replace('_', '-')}: {'MAX_TOKENS' if isinstance(e, MaxTokens) else 'boş döküm'}, "
                          f"komşu dilimler de seyrek — boş kabul edildi",
                          flush=True)
                    metin, model = "", TRANSKRIPT
                elif harf not in "AC" or derinlik >= 3:
                    raise RuntimeError(f"{ad}: üç kez bölündükten sonra "
                                       f"{'MAX_TOKENS' if isinstance(e, MaxTokens) else 'boş döküm'}") from e
                else:
                    yari = uzunluk / 2
                    metinler = [parcayi_uret(bas + j * yari, yari, f"{ad}{ek}",
                                             klasor / f"{ad}{ek}.txt", derinlik + 1)
                                for j, ek in enumerate("ab")]
                    metin = " ".join(metinler)
                    model = TRANSKRIPT
            yaz_metin(hedef, metin.strip() + "\n")
            if harf == "B":
                yaz_metin(klasor / "B_model.txt", model + "\n")
            print(f"{istemci.n} {hedef.name}: {model}, {len(words(metin))} kelime", flush=True)
            return metin.strip()
        finally:
            gecici.unlink(missing_ok=True)

    for i, (bas, uzunluk) in enumerate(plan):
        hedef = klasor / (f"{harf}_tam.txt" if harf == "A" and len(plan) == 1
                           else f"{harf}_{i:02d}.txt")
        parcayi_uret(bas, uzunluk, f"{harf}_{i:02d}", hedef)
    dosyalar = [(klasor / (f"{harf}_tam.txt" if harf == "A" and len(plan) == 1
                            else f"{harf}_{i:02d}.txt")) for i in range(len(plan))]
    birlesik = " ".join(p.read_text(encoding="utf-8").strip() for p in dosyalar)
    yaz_metin(klasor / f"{harf}.txt", birlesik + "\n")
    return birlesik


# 08.10.2026: 19 kesitlik tek istekte Gemini her kimliği döndürmeyince doğrulama düşüyordu (16. sohbet); küçük gruplarla istek başarısı arttı.
HAKEM_GRUP = 8


def hakem_kimlik(c):
    """Model kimliği «KESİT 84» diye geri verebiliyor (09.10.2026: 12, 13, 18, 30 bu yüzden «geçersiz yanıt» oldu); kimlik yalnız sayıdır."""
    m = re.search(r"\d+", str(c.get("kimlik", ""))) if isinstance(c, dict) else None
    return m.group() if m else ""


HAKEM_EN_AZ_OY = 2      # kullanıcı 11.10.2026 «iki hakem uyuşsun»: karar için iki ayrı model aynı seçeneği seçmeli
HAKEM_EN_COK_OY = 3     # ilk ikisi ayrışırsa üçüncü sorulur; üçü de ayrıysa kesit çözülmeden kalır, yeniden sorulmaz
# 14.10.2026: 12.10'da 145 (642 fark) günün bütün hakem payını tek başına yedi, ardından gelen üç sohbet hiç hakem
# görmedi. Bir sohbet bir çalıştırmada en çok bu kadar hakem isteği yapar; kalan kesitler kök kuralıyla gider.
HAKEM_SOHBET_TAVANI = int(os.environ.get("HAKEM_SOHBET_TAVANI", "12"))


def hakem_oyu(yanit, secenek):
    """Hakemin seçtiği seçenek metni; «hiçbiri», geçersiz yanıt ya da 0,6'nın altında eminlik None."""
    secim, emin = yanit.get("secim"), yanit.get("emin", 0)
    return (secenek[secim-1] if isinstance(secim, int) and not isinstance(secim, bool)
            and 1 <= secim <= len(secenek) and isinstance(emin, (int, float))
            and emin >= .6 else None)


def hakem_karari(oylar):
    """En az HAKEM_EN_AZ_OY hakemin birleştiği seçenek; yoksa None.

    09.10.2026 ölçümü: üç hakem 8 kesitin 6'sında ayrıştı ve karar çoğu kez en zayıf modelin (flash-lite) tek oyuydu."""
    verilen = [o["oy"] for o in oylar if o.get("oy")]
    return next((oy for oy in dict.fromkeys(verilen) if verilen.count(oy) >= HAKEM_EN_AZ_OY), None)


def hakem_model_sirasi():
    """Günlük yerel sayaçta en çok hakkı kalanı önce dene."""
    sayac = kota.sayilar()
    tavan = kota.tavan()
    return sorted(HAKEM_MODELLERI, key=lambda m: -(tavan - sayac.get(m, 0)))


def hakem_zamanlari(klasor, sure, uzlasi):
    """A dökümündeki sözcükleri kendi ses parçalarına doğrusal yerleştir."""
    a_yolu = klasor / "A.txt"
    a = words(a_yolu.read_text(encoding="utf-8")) if a_yolu.is_file() else words(uzlasi)
    plan = parca_plan(sure, "A")
    yollar = [klasor / ("A_tam.txt" if len(plan) == 1 else f"A_{i:02d}.txt")
              for i in range(len(plan))]
    zamanlar = []
    if yollar and all(yol.is_file() for yol in yollar):
        for (bas, uzunluk), yol in zip(plan, yollar):
            adet = len(words(yol.read_text(encoding="utf-8")))
            zamanlar.extend(bas + uzunluk * i / max(1, adet) for i in range(adet))
    if len(zamanlar) != len(a):
        zamanlar = [sure * i / max(1, len(a)) for i in range(len(a))]
    esleme = {}
    uz = words(uzlasi)
    for blok in SequenceMatcher(None, [norm(w) for w in uz],
                                 [norm(w) for w in a], autojunk=False).get_matching_blocks():
        for i in range(blok.size):
            esleme[blok.a + i] = blok.b + i
    return zamanlar, esleme


def hakemlik(istemci, ses, sure, klasor, uzlasi, cozulmedi, b_model=None):
    yol = klasor / "hakem.json"
    sonuc = oku_json(yol)
    uz = uzlasi.split()
    zamanlar, esleme = hakem_zamanlari(klasor, sure, uzlasi)
    sorular = []
    for x in cozulmedi:
        kimlik = str(x["sira"])
        onceki_oylar = list(sonuc.get(kimlik, {}).get("oylar", []))
        if sonuc.get(kimlik, {}).get("karar") or len(onceki_oylar) >= HAKEM_EN_COK_OY:
            continue
        secenekler = [s for s in dict.fromkeys([x["A"], x["B"], x["C"]]) if s.strip()]
        sonra = " ".join(uz[x["sira"] + len(x["A"].split()):x["sira"] + len(x["A"].split()) + 6])
        a_sira = x.get("a_sira")
        if not isinstance(a_sira, int):
            a_sira = next((esleme[j] for d in range(60) for j in
                           (x["sira"] - d, x["sira"] + d) if j in esleme), 0)
        zaman = zamanlar[min(max(0, a_sira), len(zamanlar)-1)] if zamanlar else 0
        sorular.append({"kimlik": kimlik, "once": " ".join(uz[max(0, x["sira"]-8):x["sira"]]),
                        "sonra": sonra, "secenekler": secenekler, "zaman": zaman,
                        "fark": x, "oylar": onceki_oylar})
    if not sorular:
        if sonuc.pop("_durum", None) is not None:
            sonuc.pop("sebep", None)
            yaz_json(yol, sonuc)
        return sonuc
    istek = 0
    for bas in range(0, len(sorular), HAKEM_GRUP):
        grup = sorular[bas:bas+HAKEM_GRUP]
        try:
            if Istekci._calisma_hakem_kota_doldu:
                raise KotaDoldu("Bu çalıştırmada hakem kotası doldu")
            kesitler = {}       # kimlik -> ([soru metni, ses kesiti], kesit süresi); ses bir kez kesilir, her hakeme aynısı gider
            with tempfile.TemporaryDirectory(prefix="mof_hakem_") as gecici:
                for q in grup:
                    secenek_metin = " ".join(
                        f"{i}) «{secenek}»" for i, secenek in enumerate(q["secenekler"], 1))
                    soru = {"text": (
                        f"KESİT {q['kimlik']}: önce «{q['once']}», sonra «{q['sonra']}», "
                        f"seçenekler: {secenek_metin} {len(q['secenekler'])+1}) hiçbiri. "
                        'Yalnız JSON dizi ver: [{"kimlik":"...","secim":1,'
                        '"duyulan":"...","emin":0.0}]. Eminlik 0-1; tahmin etme.')}
                    baslangic = max(0, q["zaman"] - 15)
                    uzunluk = min(30, max(0, sure - baslangic))
                    kesit = Path(gecici) / f"{q['kimlik']}.mp3"
                    parcala(ses, kesit, baslangic, uzunluk)
                    kesitler[q["kimlik"]] = ([soru, {"inline_data": {
                        "mime_type": "audio/mp3",
                        "data": base64.b64encode(kesit.read_bytes()).decode("ascii")}}], uzunluk)
            # Kesit, iki ayrı model aynı seçenekte birleşince karara bağlanır: ilk tur herkese, ikinci tur yine herkese,
            # üçüncü tur yalnız ayrışanlara sorulur. Oylar her turdan sonra yazılır; kota biterse sonraki çalışma eksik oyu tamamlar.
            for tur in range(HAKEM_EN_COK_OY):
                soran = [q for q in grup if not hakem_karari(q["oylar"])
                         and len(q["oylar"]) < HAKEM_EN_COK_OY]
                oy_veren = {o["model"] for q in soran for o in q["oylar"]}
                modeller = [m for m in hakem_model_sirasi() if m not in oy_veren]
                if not soran or not modeller:
                    break
                if istek >= HAKEM_SOHBET_TAVANI:
                    raise HakemTavani(f"sohbet başına {HAKEM_SOHBET_TAVANI} hakem isteği doldu")
                istek += 1
                model, cevap = istemci.sor(
                    None, f"hakem-{bas//HAKEM_GRUP+1}" + (f"/{tur+1}" if tur else ""), modeller,
                    json_cevap=True,
                    dogrula=lambda x, kimlikler={q["kimlik"] for q in soran}: (
                        isinstance(x, list) and kimlikler.issubset({hakem_kimlik(c) for c in x})),
                    parca_suresi_sn=sum(kesitler[q["kimlik"]][1] for q in soran),
                    icerik_parcalari=[p for q in soran for p in kesitler[q["kimlik"]][0]])
                yanitlar = {hakem_kimlik(c): c for c in cevap if isinstance(c, dict)}
                for q in soran:
                    yanit = yanitlar.get(q["kimlik"], {})
                    q["oylar"].append({"model": model, "cevap": yanit,
                                       "oy": hakem_oyu(yanit, q["secenekler"])})
                    sonuc[q["kimlik"]] = dict(
                        q["fark"], model="+".join(o["model"] for o in q["oylar"]), cevap=yanit,
                        secenekler=q["secenekler"], oylar=q["oylar"], karar=hakem_karari(q["oylar"]))
                yaz_json(yol, sonuc)
            sonuc.pop("_durum", None)
            sonuc.pop("sebep", None)
            yaz_json(yol, sonuc)
        except Exception as e:
            if isinstance(e, KotaDoldu):
                Istekci._calisma_hakem_kota_doldu = True
            sonuc["_durum"] = "yapilamadi"
            sonuc["sebep"] = f"{type(e).__name__}: {e}"[:500]
            yaz_json(yol, sonuc)
            print(f"{istemci.n} hakem: {sonuc['sebep']}; kök kuralıyla devam", flush=True)
            break
    return sonuc


def durum_yaz(n, deger, hata=None, kullanim=None):
    durum = oku_json(DURUM)
    kayit = durum.setdefault(str(n), {})
    kayit.setdefault("adim", {})["dokum"] = deger
    if kullanim is not None:
        kayit["gemini_istek_sayisi"] = len(kullanim)
        kayit["gemini_token_toplami"] = {k: sum(x.get("usageMetadata", {}).get(k, 0) or 0 for x in kullanim)
                                          for k in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")}
    if hata:
        # 14.10.2026: yalnız gerçek hata sayılır; kota/yoğunluk durması sayılmaz (üç hatada sohbet kalıcı atlanıyor).
        if deger == "hata":
            kayit["hata_sayisi"] = kayit.get("hata_sayisi", 0) + 1
        kayit["son_hata"] = str(hata)[:500]
    kayit["guncelleme"] = simdi()
    yaz_json(DURUM, durum)


def hata_sifirla(bolumler):
    durum = oku_json(DURUM)
    for n in bolumler:
        kayit = durum.setdefault(str(n), {})
        kayit.setdefault("adim", {})["dokum"] = "bekliyor"
        kayit["hata_sayisi"] = 0
        kayit["guncelleme"] = simdi()
        print(f"{n}: dokum=bekliyor, hata_sayisi=0")
    yaz_json(DURUM, durum)


def bolum_isle(n, sakla=False):
    env = oku_json(KOK / "envanter.json")[str(n)]
    klasor = VERI / str(n)
    klasor.mkdir(parents=True, exist_ok=True)
    son = klasor / "uzlasi_son.txt"
    if son.exists() and (klasor / "dokum_rapor.json").exists():
        durum_yaz(n, "tamam")
        print(f"{n}: önbellekte tamam", flush=True)
        return
    try:
        istemci = Istekci(n, klasor)
        ses, sure = ses_ve_sure(n, klasor, env["video"])
        A = metinleri_uret(istemci, ses, sure, klasor, "A")
        B = metinleri_uret(istemci, ses, sure, klasor, "B", len(words(A)))
        C = metinleri_uret(istemci, ses, sure, klasor, "C")
        uz_yol, coz_yol, say_yol = [klasor / ad for ad in ("uzlasi.txt", "cozulmedi.json", "oylama.json")]
        if all(p.exists() for p in (uz_yol, coz_yol, say_yol)):
            uzlasi, cozulmedi, sayac = (uz_yol.read_text(encoding="utf-8"),
                                       oku_json(coz_yol), oku_json(say_yol))
        else:
            altyazi = (klasor / "altyazi.txt").read_text(encoding="utf-8") if (klasor / "altyazi.txt").exists() else ""
            uzlasi, cozulmedi, sayac = oyla(A, B, C, altyazi)
            yaz_metin(uz_yol, uzlasi)
            yaz_json(coz_yol, cozulmedi)
            yaz_json(say_yol, sayac)
        b_model_yol = klasor / "B_model.txt"
        b_model = b_model_yol.read_text(encoding="utf-8").strip() if b_model_yol.exists() else None
        hakem = hakemlik(istemci, ses, sure, klasor, uzlasi, cozulmedi, b_model)
        sonuc = uzlasi.split()
        kararsiz = 0
        for x in reversed(cozulmedi):
            karar, belirsiz = son_karar(x, hakem)
            kararsiz += belirsiz
            sonuc[x["sira"]:x["sira"]+len(x["A"].split())] = [karar]
        yaz_metin(son, " ".join(sonuc) + "\n")
        kullanim = istemci.kullanim
        rapor = {"bolum": n, "sure_sn": round(sure, 2), "sure_dk": round(sure/60, 2),
                 "kelime": {h: len(words(m)) for h, m in (("A", A), ("B", B), ("C", C))},
                 "ortusme_AB_yuzde": sirali_ortusme(A, B),
                 "ortusme_AC_yuzde": sirali_ortusme(A, C),
                 "fark": sayac["fark"],
                 "cozulen": sayac["A"] + sayac["B"] + sayac["altyazi"] + len(cozulmedi) - kararsiz,
                 "oylama": sayac, "hakem": sum(k.isdigit() for k in hakem), "kararsiz": kararsiz,
                 "kelime_dakika": round(len(words(A))/(sure/60), 2),
                 "modeller": sorted({x["model"] for x in kullanim}),
                 "istek_sayisi": len(kullanim),
                 "token_toplami": {k: sum(x.get("usageMetadata", {}).get(k, 0) or 0 for x in kullanim)
                                    for k in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")}}
        yaz_json(klasor / "dokum_rapor.json", rapor)
        if not sakla:
            ses.unlink(missing_ok=True)
        durum_yaz(n, "tamam", kullanim=kullanim)
        print(f"{n}: tamam; {rapor['fark']} fark, {kararsiz} kararsız", flush=True)
    except KotaDoldu as e:
        durum_yaz(n, "kota", e)
        raise
    except Exception as e:
        durum_yaz(n, "hata", e)
        raise


def yalniz_hakem(n):
    """Hazır uzlaşıyı kesitli hakem isteğiyle güncelle; A/B/C dökümü yapma."""
    klasor = VERI / str(n)
    uz_yol, coz_yol = klasor / "uzlasi.txt", klasor / "cozulmedi.json"
    if not uz_yol.is_file() or not coz_yol.is_file():
        raise FileNotFoundError(f"{n}: uzlasi.txt ve cozulmedi.json gerekli")
    uzlasi, cozulmedi = uz_yol.read_text(encoding="utf-8"), oku_json(coz_yol)
    onceki = oku_json(klasor / "hakem.json")
    bekleyen = [x for x in cozulmedi if not onceki.get(str(x["sira"]), {}).get("karar")]
    if bekleyen:
        env = oku_json(KOK / "envanter.json")[str(n)]
        ses, sure = ses_ve_sure(n, klasor, env["video"])
        b_model_yol = klasor / "B_model.txt"
        b_model = b_model_yol.read_text(encoding="utf-8").strip() if b_model_yol.exists() else None
        hakemlik(Istekci(n, klasor), ses, sure, klasor, uzlasi, cozulmedi, b_model)
    kararsiz = uzlasi_son_uret(klasor)
    print(f"{n}: uzlaşı son üretildi; hakeme sorulan={len(bekleyen)}, kararsız={kararsiz}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bolumler", nargs="+", type=int)
    p.add_argument("--sakla", action="store_true")
    p.add_argument("--yalniz-uzlasi", action="store_true", help="Önbellekteki kararları birleştir; Gemini çağırma")
    p.add_argument("--yalniz-hakem", action="store_true", help="Hazır uzlaşıdan yalnız kesitli hakem isteği yap")
    p.add_argument("--hata-sifirla", action="store_true", help="Dökümü bekliyor yap ve hata sayısını sıfırla")
    args = p.parse_args()
    if sum((args.yalniz_uzlasi, args.yalniz_hakem, args.hata_sifirla)) > 1:
        p.error("--yalniz-uzlasi, --yalniz-hakem ve --hata-sifirla birlikte kullanılamaz")
    if any(n < 1 or (n > 150 and not ek_mi(n)) for n in args.bolumler):
        p.error("Bölüm 1–150 arasında (ya da ek liste numarası) olmalı")
    if args.hata_sifirla:
        hata_sifirla(args.bolumler)
        return 0
    for n in args.bolumler:
        try:
            if args.yalniz_uzlasi:
                print(f"{n}: uzlaşı son üretildi; kararsız={uzlasi_son_uret(VERI / str(n))}")
            elif args.yalniz_hakem:
                yalniz_hakem(n)
            else:
                bolum_isle(n, args.sakla)
        except KotaDoldu as e:
            print(f"Kota doldu: {e}", file=sys.stderr)
            return 2
        except Exception as e:
            gunluk().exception("%s döküm hatası", n)
            print(f"{n}: HATA: {e}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
