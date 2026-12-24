"""Pemasang Laboratorium Virtual SaltSim ke aplikasi Streamlit.

Pakai:
    from saltsim_lab import render_lab, config_from_stages
    cfg = config_from_stages(st.session_state.stages)   # urutan tahap dari simulator
    render_lab(cfg, height=720)

Berkas saltsim_lab.html harus berada di folder yang sama dengan berkas ini.
"""
import json
import re
from pathlib import Path

_HTML = Path(__file__).with_name("saltsim_lab.html")
_PLACEHOLDER = "/*__CONFIG__*/null"

# Kata kunci nama tahap di simulator -> jenis bentuk 3D di laboratorium virtual.
_RULES = [
    (r"koagulasi|flokulasi|coag", "coag"),
    (r"clarifier|pengendap", "clarifier"),
    (r"ultrafiltrasi|\buf\b", "uf"),
    (r"antiscalant|cartridge", "cartridge"),
    (r"nanofiltrasi|\bnf\b", "nf"),
    (r"lsrro|low.?salt", "lsrro"),
    (r"oaro|osmotic", "oaro"),
    (r"swro|pressure exchanger|\bro\b|osmosis balik", "swro"),
    (r"tambak|surya", "generic"),          # tambak evaporasi surya: belum ada bentuk 3D, jangan terbaca "evapor" → MVC
    (r"mvc|vapor|evapor", "mvc"),
    (r"kristal|crystal", "crystallizer"),
]


def guess_type(name: str) -> str:
    """Tebak jenis tahap dari namanya. Yang tidak dikenal menjadi 'generic'."""
    low = (name or "").lower()
    for pattern, kind in _RULES:
        if re.search(pattern, low):
            return kind
    return "generic"


def config_from_stages(stages, trains=1, editor=True, row_width=68):
    """Ubah daftar tahap simulator menjadi konfigurasi laboratorium.

    stages: daftar string nama tahap, atau daftar dict dengan kunci
            'm' atau 'name' (nama), 'skip' (bool), 'trains' (int), 'type' (opsional).
    trains: jumlah train paralel bawaan bila tahap tidak menyebutnya.
    editor: False menyembunyikan tombol "Atur tahap" (untuk tampilan pelanggan).
    """
    out = []
    for i, s in enumerate(stages):
        if isinstance(s, str):
            s = {"name": s}
        name = s.get("name") or s.get("m") or s.get("label") or ""
        out.append({
            "id": s.get("id") or f"st{i}",
            "type": s.get("type") or guess_type(name),
            "trains": int(s.get("trains") or trains),
            "skip": bool(s.get("skip", False)),
        })
    return {"stages": out, "editor": editor, "rowWidth": row_width}


def build_html(config=None) -> str:
    """HTML lengkap dengan konfigurasi tertanam (untuk st.components.v1.html atau iframe srcdoc)."""
    html = _HTML.read_text(encoding="utf-8")
    payload = "null" if config is None else json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
    return html.replace(_PLACEHOLDER, payload, 1)


def render_lab(config=None, height=720):
    """Tampilkan laboratorium virtual di Streamlit."""
    import streamlit.components.v1 as components
    components.html(build_html(config), height=height, scrolling=False)
