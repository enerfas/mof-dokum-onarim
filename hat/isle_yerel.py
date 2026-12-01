"""Gemini web dökümlerini Gemini API'siz işler (kullanıcı 01.12.2026: «geminiye çevirttiğin metinleri işleyebilirsin»).

A/B/C parçaları `veri/<n>/` altında hazır olmalı. Döküm adımı API'ye hiç gitmez (Istekci.sor engellenir); oylama yereldir.
Hakem (çözülmemiş farklar) ve bölümleme Gemini/Evren yerine abonelikle `claude -p` (ANTHROPIC_API_KEY ortamdan çıkarılır).
Hakem yalnız metin bağlamıyla seçer; seçemezse karar vermez (kök kuralı / ⟦?⟧ — taslak kapısı bunu sayar).

python hat/isle_yerel.py 22 [35 ...] [--yalniz-dokum]
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent))
import dokum  # noqa: E402
import kur  # noqa: E402
import evren  # noqa: E402
from ortak import VERI, oku_json, yaz_json, yaz_metin  # noqa: E402

HAKEM_MODEL = os.environ.get("YEREL_HAKEM_MODEL", "claude-sonnet-5-5")
BOLUMLEME_MODEL = os.environ.get("YEREL_BOLUMLEME_MODEL", "claude-opus-5-5")
GRUP = 40
KAYIT = Path(__file__).parent.parent / "logs" / "isle_yerel.log"


class ApiYasak(RuntimeError):
    pass


def _yasak(*a, **k):
    raise ApiYasak("isle_yerel: Gemini/Evren API çağrısı yasak (parça eksik olabilir)")


dokum.Istekci.sor = _yasak
evren.EvrenIstemci.sohbet = _yasak
kur.EvrenIstemci.sohbet = _yasak


def claude(istem: str, model: str, zaman: int = 900) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    r = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--output-format", "json"],
                       input=istem, capture_output=True, text=True, encoding="utf-8", env=env, timeout=zaman)
    if r.returncode:
        raise RuntimeError(f"claude -p {r.returncode}: {r.stderr[-300:]}")
    d = json.loads(r.stdout)
    if d.get("is_error"):
        raise RuntimeError(f"claude -p hata: {str(d.get('result'))[:300]}")
    with open(KAYIT, "a", encoding="utf-8") as f:
        f.write(json.dumps({"model": model, "usage": d.get("usage"), "maliyet_gosterge": d.get("total_cost_usd")},
                           ensure_ascii=False) + "\n")
    return d.get("result") or ""


def json_al(metin: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", metin, re.S)
    if m:
        metin = m.group(1)
    bas = min([i for i in (metin.find("["), metin.find("{")) if i >= 0] or [0])
    return json.loads(metin[bas:])


HAKEM_ISTEM = """Bir tasavvuf sohbetinin (Mustafa Özbağ Efendi, Türkçe) sesinden üç bağımsız döküm (A, B, C) çıkarıldı.
Aşağıdaki kesitlerde dökümler ayrışıyor. Her kesit için önceki ve sonraki sözcüklerle bağlama bakarak HANGİ SEÇENEĞİN
konuşmada söylenmiş olma ihtimali en yüksek olduğunu seç. Kurallar:
- Yalnız verilen seçeneklerden birini seç; yeni sözcük uydurma, düzeltme yapma, birleştirme yapma.
- Boş seçenek («») = o dökümde bu kesitte hiçbir şey yok demektir; öbürleri gerçek konuşma gibi duruyorsa boşu seçme.
- Bağlam yeterince açık değilse ya da seçenekler eşit derecede olasıysa 0 ver (karar sesle verilecek). Tahmin etme.
- Dilbilgisi ve anlam bütünlüğü, tekrar/kopya izleri (bir dökümün önceki cümleyi yinelemesi), [Dinleyici]/SORU:/CEVAP: işaretlerinin
  yerinde olup olmadığı ipucudur.
Yalnız JSON dizi ver: [{"kimlik":"...","secim":<seçenek no ya da 0>,"emin":0.0-1.0}]

"""


def hakemlik_claude(istemci, ses, sure, klasor, uzlasi, cozulmedi, b_model=None):
    yol = klasor / "hakem.json"
    sonuc = oku_json(yol)
    uz = uzlasi.split()
    sorular = []
    for x in cozulmedi:
        kimlik = str(x["sira"])
        if sonuc.get(kimlik, {}).get("karar") or sonuc.get(kimlik, {}).get("claude"):
            continue
        secenekler = list(dict.fromkeys([x["A"], x["B"], x["C"]]))
        if len([s for s in secenekler if s.strip()]) < 1:
            continue
        son = x["sira"] + len(x["A"].split())
        sorular.append({"kimlik": kimlik, "once": " ".join(uz[max(0, x["sira"] - 25):x["sira"]]),
                        "sonra": " ".join(uz[son:son + 25]), "secenekler": secenekler, "fark": x})
    for bas in range(0, len(sorular), GRUP):
        grup = sorular[bas:bas + GRUP]
        metin = HAKEM_ISTEM + "\n".join(
            f"KESİT {q['kimlik']}: önce «{q['once']}» | sonra «{q['sonra']}» | seçenekler: "
            + " ".join(f"{i}) «{s}»" for i, s in enumerate(q["secenekler"], 1)) for q in grup)
        for deneme in range(2):
            try:
                cevap = json_al(claude(metin, HAKEM_MODEL))
                yanit = {str(c.get("kimlik", "")).replace("KESİT", "").strip(): c for c in cevap if isinstance(c, dict)}
                break
            except (json.JSONDecodeError, ValueError, RuntimeError) as e:
                print(f"{istemci.n} hakem grubu {bas // GRUP + 1}: {e}; yeniden", flush=True)
                yanit = {}
        for q in grup:
            c = yanit.get(q["kimlik"], {})
            try:
                secim = int(c.get("secim", 0))
                emin = float(c.get("emin", 0))
            except (TypeError, ValueError):
                secim, emin = 0, 0.0
            karar = q["secenekler"][secim - 1] if 1 <= secim <= len(q["secenekler"]) and emin >= 0.6 else None
            sonuc[q["kimlik"]] = dict(q["fark"], model=f"claude-metin/{HAKEM_MODEL}", cevap=c, secenekler=q["secenekler"],
                                      claude=True, karar=karar)
        yaz_json(yol, sonuc)
    return sonuc


def bolumleme_claude(n, cs, ek_baslik=None):
    # kur.bolumleme_iste'nin istemi ve doğrulaması aynen; yalnız model değişir.
    yakala = {}

    def sahte_sohbet(self, istem, modeller, dogrula=None):
        yakala["istem"], yakala["dogrula"] = istem, dogrula
        raise RuntimeError("yakalandı")
    eski = kur.EvrenIstemci.sohbet
    kur.EvrenIstemci.sohbet = sahte_sohbet
    eski_sor = dokum.Istekci.sor

    def sahte_sor(self, ses, ad, modeller, istem=None, json_cevap=False, dogrula=None, **k):
        yakala.setdefault("istem", istem)
        yakala.setdefault("dogrula", dogrula)
        raise ApiYasak("yakalandı")
    dokum.Istekci.sor = sahte_sor
    try:
        _orijinal(n, cs, ek_baslik)
    except (ApiYasak, RuntimeError):
        pass
    finally:
        kur.EvrenIstemci.sohbet = eski
        dokum.Istekci.sor = eski_sor
    for deneme in range(3):
        cevap = json_al(claude(yakala["istem"], BOLUMLEME_MODEL, 1800))
        if yakala["dogrula"](cevap):
            cevap["model"] = f"claude/{BOLUMLEME_MODEL}"
            return cevap
        print(f"{n} bölümleme geçersiz, yeniden ({deneme + 1})", flush=True)
    raise RuntimeError(f"{n}: bölümleme üç denemede geçerli değil")


_orijinal = kur.bolumleme_iste
dokum.hakemlik = hakemlik_claude
kur.bolumleme_iste = bolumleme_claude


def main():
    yalniz_dokum = "--yalniz-dokum" in sys.argv
    for a in [x for x in sys.argv[1:] if not x.startswith("--")]:
        n = int(a)
        try:
            dokum.bolum_isle(n, sakla=True)
            r = oku_json(VERI / str(n) / "dokum_rapor.json")
            print(f"{n}: döküm tamam — fark {r.get('fark')}, kararsız {r.get('kararsiz')}, AB %{r.get('ortusme_AB_yuzde')}", flush=True)
            if not yalniz_dokum:
                k = kur.bolum_kur(n)
                print(f"{n}: taslak — sadakat %{k['sadakat_yuzde']}, {k['bolum_sayisi']} bölüm, «…» {k['belirsiz']}", flush=True)
        except Exception as e:
            print(f"{n}: HATA {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
