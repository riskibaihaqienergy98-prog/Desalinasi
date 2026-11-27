"""Tes kamus Bahasa Indonesia dan daftar input Ringkas."""
import csv
import json
from pathlib import Path

from core.terjemahan import FILE_KAMUS, t
from tools.ekstrak_teks import kumpulkan

AKAR = Path(__file__).resolve().parent.parent


def test_semua_teks_katalog_sudah_diterjemahkan():
    from core.terjemahan import _pola, kamus

    belum = [x for x in kumpulkan() if x not in kamus() and not _pola(x)]
    assert belum == [], f"{len(belum)} teks belum diterjemahkan, mis. {belum[:5]}"


# Teks yang hanya muncul pada opsi build non-bawaan (katalog dibuat dengan opsi bawaan).
# Sumber: audit semua kombinasi opsi (GAC 32 kombinasi, SWRO pump-as-turbine, LSRRO 1–8 tahap).
TEKS_VARIAN = [
    "Diffusivity", "Energy recovery device efficiency", "Film transfer coefficient shape correction factor",
    "GAC media particle porosity", "Molar volume", "Particle porosity of the GAC media", "SCF", "SPDFR",
    "Surface-to-pore diffusion flux ratio", "Tortuosity", "m3/mol",
    "Tortuosity of the path that the adsorbate must take as compared to the radius",
    "RO Stage 8 membrane area", "RO Stage 7 water permeability coefficient", "ERD 7 efficiency",
    "OARO 7 water permeability coefficient",
]


def test_teks_varian_opsi_sudah_diterjemahkan():
    belum = [x for x in TEKS_VARIAN if t(x) == x]
    assert belum == [], belum


def test_kamus_tanpa_duplikat_dan_templat_konsisten():
    with FILE_KAMUS.open(encoding="utf-8", newline="") as f:
        baris = list(csv.DictReader(f))
    asli = [b["asli"] for b in baris]
    assert len(asli) == len(set(asli))
    for b in baris:
        assert b["indonesia"], b["asli"]
        assert b["asli"].count("{") == b["indonesia"].count("{"), b["asli"]


def test_contoh_terjemahan():
    assert t("RO Stage 2 membrane area") == "Luas membran RO tahap 2"
    assert t("SO4_2- concentration") == "Konsentrasi SO₄²⁻"
    assert t("Primary clarifier X_BH split fraction") == "Fraksi split X_BH clarifier primer"
    assert t("Inlet heterotrophic biomass split fraction") == "Fraksi split biomassa heterotrof masuk"
    assert t("Levelized cost of water") == "Biaya air terlevelisasi (LCOW)"
    assert t("teks tidak dikenal") == "teks tidak dikenal"  # jatuh ke teks asli
    assert t(None) is None and t("") == ""


def test_input_ringkas_ada_di_katalog():
    ringkas = json.loads((AKAR / "data" / "ringkas.json").read_text(encoding="utf-8"))
    # Input ini hanya muncul untuk opsi ERD pressure exchanger (katalog memakai opsi bawaan).
    bersyarat = {"Pressure exchanger efficiency", "Booster pump efficiency"}
    for fid, nama in ringkas.items():
        katalog = json.loads((AKAR / "data" / "katalog" / f"{fid}.json").read_text(encoding="utf-8"))
        ada = {e["name"] for e in katalog["exports"] if e["is_input"] and not e["is_readonly"]}
        hilang = [n for n in nama if n not in ada and n not in bersyarat]
        assert not hilang, (fid, hilang)
