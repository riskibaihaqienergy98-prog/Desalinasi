"""Penerjemah istilah WaterTAP (Inggris) ke Bahasa Indonesia.

Kamus ada di `data/terjemahan.csv` (kolom: asli, indonesia). Teks yang belum
ada di kamus ditampilkan apa adanya (bahasa Inggris), sehingga aplikasi tidak
pernah error karena terjemahan yang kurang. Kamus bisa direvisi langsung di
file CSV tanpa mengubah kode.
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

FILE_KAMUS = Path(__file__).resolve().parent.parent / "data" / "terjemahan.csv"


@lru_cache(maxsize=1)
def kamus() -> dict[str, str]:
    if not FILE_KAMUS.exists():
        return {}
    with FILE_KAMUS.open(encoding="utf-8", newline="") as f:
        return {
            baris["asli"]: baris["indonesia"]
            for baris in csv.DictReader(f)
            if baris.get("asli") and baris.get("indonesia")
        }


def _normal(teks: str) -> str:
    return re.sub(r"\s+", " ", teks).strip()


# Lokasi aliran pada model air limbah (BSM2) untuk aturan pola di bawah.
LOKASI = {
    "Feed": "umpan",
    "Product": "produk",
    "Treated": "air olahan",
    "Primary clarifier": "clarifier primer",
    "Primary clarifier effluent": "efluen clarifier primer",
    "Primary clarifier underflow": "underflow clarifier primer",
    "8Primary clarifier underflow": "underflow clarifier primer",
    "Secondary clarifier": "clarifier sekunder",
    "Secondary clarifier inlet": "inlet clarifier sekunder",
    "Thickener inlet": "inlet thickener",
    "Dewatering unit liquid outlet": "outlet cair unit dewatering",
    "Dewatering unit overflow": "overflow unit dewatering",
    "Dewatered sludge": "lumpur hasil dewatering",
    "Dewatered sludge outlet": "outlet lumpur hasil dewatering",
    "Anaerobic digester inlet": "inlet digester anaerobik",
    "Anaerobic digester outlet": "outlet digester anaerobik",
    "Anaerobic digester liquid outlet": "outlet cair digester anaerobik",
    "Anaerobic digester vapor": "uap digester anaerobik",
    "Anaerobic digester vapor outlet": "outlet uap digester anaerobik",
    "ASP recycle": "resirkulasi ASP",
    "ASP recycle inlet": "inlet resirkulasi ASP",
    "ASM1/ADM1 inlet": "inlet ASM1/ADM1",
    "ASM1/ADM1 interface inlet": "inlet antarmuka ASM1/ADM1",
    "ADM1/ASM1 outlet": "outlet ADM1/ASM1",
    "ADM1/ASM1 interface outlet": "outlet antarmuka ADM1/ASM1",
    "ASM2D/ADM1 inlet": "inlet ASM2D/ADM1",
    "ASM2D/ADM1 interface inlet": "inlet antarmuka ASM2D/ADM1",
    "ADM1/ASM2D inlet": "inlet ADM1/ASM2D",
    "ADM1/ASM2D outlet": "outlet ADM1/ASM2D",
    "ADM1/ASM2D interface outlet": "outlet antarmuka ADM1/ASM2D",
}

# Zat/komponen (kunci huruf kecil) untuk pola "(Inlet|Outlet) <zat> concentration|split fraction".
ZAT = {
    "acetate degraders": "pendegradasi asetat",
    "active autotrophic biomass": "biomassa autotrof aktif",
    "active heterotrophic biomass": "biomassa heterotrof aktif",
    "alkalinity": "alkalinitas",
    "amino acid degraders": "pendegradasi asam amino",
    "amino acids": "asam amino",
    "ammonium and ammonia nitrogen": "nitrogen amonium dan amonia",
    "ammonium plus ammonia nitrogen": "nitrogen amonium + amonia",
    "autotrophic nitrifying biomass": "biomassa autotrof penitrifikasi",
    "biodegradable organic nitrogen": "nitrogen organik terurai hayati",
    "carbohydrates": "karbohidrat",
    "carbon dioxide gas": "gas karbon dioksida",
    "composites": "komposit",
    "dinitrogen product (from denitrification)": "produk dinitrogen (dari denitrifikasi)",
    "dissolved oxygen": "oksigen terlarut",
    "fermentable organic substrates": "substrat organik terfermentasi",
    "fermentation products (acetate)": "produk fermentasi (asetat)",
    "heterotrophic biomass": "biomassa heterotrof",
    "hydrogen degraders": "pendegradasi hidrogen",
    "hydrogen gas": "gas hidrogen",
    "inert particulate organic matter": "bahan organik partikulat inert",
    "inorganic carbon": "karbon anorganik",
    "inorganic nitrogen": "nitrogen anorganik",
    "inorganic phosphorus": "fosfor anorganik",
    "inorganic soluble phosphorus": "fosfor terlarut anorganik",
    "lipids": "lipid",
    "long chain fatty acid (lcfa) degraders": "pendegradasi asam lemak rantai panjang (LCFA)",
    "long chain fatty acids": "asam lemak rantai panjang",
    "magnesium": "magnesium",
    "methane gas": "gas metana",
    "monosaccharides": "monosakarida",
    "nitrate and nitrite nitrogen": "nitrogen nitrat dan nitrit",
    "nitrate plus nitrite nitrogen": "nitrogen nitrat + nitrit",
    "oxygen": "oksigen",
    "particulate biodegradable organic nitrogen": "nitrogen organik partikulat terurai hayati",
    "particulate inert organic matter": "bahan organik partikulat inert",
    "particulate inerts": "partikulat inert",
    "particulate products arising from biomass decay": "produk partikulat dari peluruhan biomassa",
    "phosphate-accumulating biomass": "biomassa pengakumulasi fosfat",
    "phosphorus accumulating organisms": "organisme pengakumulasi fosfor",
    "poly-phosphate": "polifosfat",
    "polyhydroxyalkanoates": "polihidroksialkanoat",
    "polyhydroxyalkanoatess": "polihidroksialkanoat",
    "polyphosphates": "polifosfat",
    "potassium": "kalium",
    "propionate degraders": "pendegradasi propionat",
    "proteins": "protein",
    "readily biodegradable substrate": "substrat mudah terurai hayati",
    "slowly biodegradable substrate": "substrat lambat terurai hayati",
    "soluble biodegradable organic nitrogen": "nitrogen organik terlarut terurai hayati",
    "soluble inert organic matter": "bahan organik terlarut inert",
    "soluble inerts": "inert terlarut",
    "sugar degraders": "pendegradasi gula",
    "total acetate": "asetat total",
    "total butyrate": "butirat total",
    "total propionate": "propionat total",
    "total valerate": "valerat total",
    "valerate and butyrate degraders": "pendegradasi valerat dan butirat",
    "water": "air",
    "total dissolved solids": "padatan terlarut total",
    "total suspended solids": "padatan tersuspensi total",
}
_POLA_ZAT = re.compile(r"^(?:(?P<arah>Inlet|Outlet) )?(?P<zat>.+?) (?P<jenis>concentration|split fraction)$")
_ARAH = {"Inlet": " masuk", "Outlet": " keluar", None: ""}


def _pola_zat(teks: str) -> str | None:
    m = _POLA_ZAT.match(teks)
    if not m or m.group("zat").lower() not in ZAT:
        return None
    awal = "Konsentrasi" if m.group("jenis") == "concentration" else "Fraksi split"
    return f"{awal} {ZAT[m.group('zat').lower()]}{_ARAH[m.group('arah')]}"


# Angka yang bukan "nomor urut" (dilindungi dari templat angka).
_LINDUNG = re.compile(
    r"(USD_\d+|[A-Z][a-z]?\d*_\d+[+-]|H2O|CO2|SO4|HCO3|CaCO3|BOD5|ADM1|ASM1|ASM2D|ASM2d|"
    r"[SX]_\w+|\$\(\d+\)|m\^?-?\d|m\*\*\d|cm\^2|\d+-day|1/n|1/yr)"
)


def _templat(teks: str) -> tuple[str, list[str]]:
    """'RO Stage 2 width' -> ('RO Stage {0} width', ['2'])."""
    angka: list[str] = []

    def ganti(m):
        angka.append(m.group(0))
        return "{%d}" % (len(angka) - 1)

    bagian = _LINDUNG.split(teks)
    hasil = [b if i % 2 else re.sub(r"\d+", ganti, b) for i, b in enumerate(bagian)]
    return "".join(hasil), angka


def _dari_templat(teks: str) -> str | None:
    kunci, angka = _templat(teks)
    if not angka or kunci not in kamus():
        return None
    try:
        return kamus()[kunci].format(*angka)
    except (IndexError, KeyError, ValueError):
        return None


_POLA = [
    (re.compile(r"^(?P<lok>.+?) (?P<komp>[SX]_\w+|H2O) concentration$"), "Konsentrasi {komp} {lok}"),
    (re.compile(r"^(?P<lok>.+?) (?P<komp>[SX]_\w+|H2O) split fraction$"), "Fraksi split {komp} {lok}"),
    (re.compile(r"^(?P<lok>.+?) flow rate$"), "Laju alir {lok}"),
]


def _pola(teks: str) -> str | None:
    for regex, templat in _POLA:
        m = regex.match(teks)
        if m and m.group("lok") in LOKASI:
            data = m.groupdict()
            data["lok"] = LOKASI[data["lok"]]
            return templat.format(**data)
    return _pola_zat(teks) or _dari_templat(teks)


def t(teks: str | None) -> str | None:
    """Terjemahkan satu teks; kembalikan teks asli jika belum ada di kamus."""
    if not teks:
        return teks
    n = _normal(teks)
    return kamus().get(n) or _pola(n) or teks


def cakupan(daftar_teks) -> tuple[int, int]:
    """(jumlah terjemahan tersedia, jumlah teks unik) — untuk tes & info."""
    unik = {_normal(x) for x in daftar_teks if x}
    ada = sum(1 for x in unik if x in kamus() or _pola(x))
    return ada, len(unik)
