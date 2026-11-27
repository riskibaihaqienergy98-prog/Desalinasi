"""
run_chain_watertap.py  -  Seawater -> NF -> SWRO -> LSRRO -> MVC  (WaterTAP 1.x)
Setiap tahap memakai keluaran tahap sebelumnya. Hasil -> chain_hasil.csv + chain_log.txt
Jalankan:  python run_chain_watertap.py
Jika suatu tahap gagal, skrip memakai neraca massa fallback (ditandai 'FALLBACK')
agar tahap berikutnya tetap jalan; kirim chain_log.txt ke saya untuk perbaikan.
"""
import csv, importlib, inspect, traceback, sys

FEED_M3H = 5000.0          # ASUMSI: debit air laut masuk [m3/h]; ubah sesuai kapasitas
RHO = 1023.0               # kg/m3 air laut (perkiraan)
# air laut (mg/L) -> kg/m3
SEAWATER = {"Na_+": 7.106, "K_+": 0.272, "Ca_2+": 0.316, "Mg_2+": 1.013,
            "SO4_2-": 2.395, "HCO3_-": 0.154}
CL = 12.861                # kg/m3, dari neraca muatan (Cl tidak terukur)
NF_REJ = {"Na_+": .10, "K_+": .10, "Ca_2+": .85, "Mg_2+": .90, "SO4_2-": .97, "HCO3_-": .50}
NF_REC = 0.75
SW_REC_MASS = 0.74
SW_BRINE_GL = 66.0
LS_BRINE_GL = 167.2

rows, log = [], []
def L(*a):
    s = " ".join(str(x) for x in a); print(s); log.append(s)

def load(names):
    for n in names:
        try:
            return importlib.import_module(n)
        except Exception as e:
            L("  gagal impor", n, "->", type(e).__name__, e)
    return None

def call(fn, **kw):
    sig = inspect.signature(fn).parameters
    return fn(**{k: v for k, v in kw.items() if k in sig})

def val(x):
    from pyomo.environ import value
    return float(value(x))

def rec(stage, **kw):
    kw["stage"] = stage; rows.append(kw)

# ---------------- 1. NF ----------------
def stage_nf():
    L("== NF ==")
    status, q_perm, ions_perm = "FALLBACK", FEED_M3H * NF_REC, None
    P = 35.0; sec = None
    try:
        nf = load(["watertap.flowsheets.nf_dspmde.nf", "watertap.examples.flowsheets.nf_dspmde.nf"])
        from watertap.core.solvers import get_solver
        solver = get_solver()
        m = nf.build()
        conc = {k: v for k, v in SEAWATER.items()}
        conc["Cl_-"] = CL
        call(nf.set_NF_feed, blk=m.fs, m=m.fs, solver=solver, flow_mass_h2o=1,
             conc_mass_phase_comp=conc, feed_mass_frac=None, mole_frac=None)
        nf.initialize(m, solver)
        nf.optimize(m, solver)
        P = val(m.fs.NF.pump.outlet.pressure[0]) / 1e5
        try: sec = val(m.fs.costing.specific_energy_consumption)
        except Exception: pass
        status = "WATERTAP"
        L("  NF tekanan optimum [bar]:", round(P, 1), " SEC:", sec)
        L("  CATATAN: ambil rekoveri & konsentrasi permeat NF dari m.fs.product (lihat display); "
          "di skrip ini aliran ke SWRO tetap memakai neraca fallback sampai nama variabel dikonfirmasi.")
    except Exception:
        L("  NF error:\n" + traceback.format_exc())
    ions_perm = {k: SEAWATER[k] * (1 - NF_REJ[k]) / (1 - NF_REC) * 1.0 for k in SEAWATER}
    ions_perm = {k: v * (1 - NF_REC) / NF_REC if False else SEAWATER[k] * (1 - NF_REJ[k]) for k in SEAWATER}
    cl_perm = sum(ions_perm.get(k, 0) * c for k, c in [("Na_+", 1/22.99), ("K_+", 1/39.1), ("Ca_2+", 2/40.08), ("Mg_2+", 2/24.31)]) * 35.45 \
              - (ions_perm["SO4_2-"] * 2/96.06 + ions_perm["HCO3_-"] / 61.02) * 35.45
    nacl_perm = ions_perm["Na_+"] * 58.44 / 22.99 if False else (ions_perm["Na_+"] + max(cl_perm, 0))
    conc_gl = nacl_perm + ions_perm["K_+"] + ions_perm["Ca_2+"] + ions_perm["Mg_2+"] + ions_perm["SO4_2-"] + ions_perm["HCO3_-"]
    L(f"  [{status}] permeat NF: {q_perm:.0f} m3/h, TDS ~{conc_gl:.1f} g/L, tekanan {P:.1f} bar")
    rec("NF", sumber=status, Q_m3h=q_perm, TDS_gL=conc_gl, P_bar=P, SEC_kWh_m3=sec)
    return q_perm, max(nacl_perm, 1.0)

# ---------------- 2. SWRO ----------------
def stage_swro(q_in, nacl_gl):
    L("== SWRO ==")
    x = nacl_gl / (RHO + 0)  # fraksi massa ~ g/L / (kg/m3*1000)
    x = nacl_gl / 1000.0 / (RHO / 1000.0)
    try:
        ro = load(["watertap.flowsheets.RO_with_energy_recovery.RO_with_energy_recovery",
                   "watertap.examples.flowsheets.RO_with_energy_recovery.RO_with_energy_recovery"])
        from watertap.core.solvers import get_solver
        solver = get_solver()
        m = ro.build()
        ro.set_operating_conditions(m, water_recovery=SW_REC_MASS, over_pressure=0.15,
                                    flow_vol=q_in / 3600.0, salt_mass_conc=x, solver=solver)
        ro.initialize_system(m, solver=solver)
        ro.solve(m, solver=solver)
        P = val(m.fs.RO.inlet.pressure[0]) / 1e5
        sec = val(m.fs.costing.specific_energy_consumption)
        lcow = val(m.fs.costing.LCOW)
        dq = val(m.fs.disposal.properties[0].flow_vol_phase["Liq"]) * 3600
        dx = val(m.fs.disposal.properties[0].mass_frac_phase_comp["Liq", "NaCl"])
        pq = val(m.fs.product.properties[0].flow_vol_phase["Liq"]) * 3600
        dgl = dx * val(m.fs.disposal.properties[0].dens_mass_phase["Liq"])
        L(f"  [WATERTAP] P={P:.1f} bar, SEC={sec:.2f} kWh/m3, LCOW={lcow:.2f} $/m3, "
          f"brine {dq:.0f} m3/h @ {dgl:.1f} g/L, produk {pq:.0f} m3/h")
        rec("SWRO", sumber="WATERTAP", Q_m3h=dq, TDS_gL=dgl, P_bar=P, SEC_kWh_m3=sec, LCOW=lcow, produk_m3h=pq)
        return dq, dgl
    except Exception:
        L("  SWRO error:\n" + traceback.format_exc())
        dq = q_in * (1 - SW_REC_MASS) * 1.0
        dgl = SW_BRINE_GL
        L(f"  [FALLBACK] brine {dq:.0f} m3/h @ {dgl:.0f} g/L")
        rec("SWRO", sumber="FALLBACK", Q_m3h=dq, TDS_gL=dgl)
        return dq, dgl

# ---------------- 3. LSRRO ----------------
def stage_lsrro(q_in, c_in):
    L("== LSRRO ==")
    rec_target = 1 - c_in / LS_BRINE_GL
    try:
        ls = load(["watertap.flowsheets.lsrro.lsrro", "watertap.examples.flowsheets.lsrro.lsrro"])
        fn = getattr(ls, "run_lsrro_case")
        L("  signature run_lsrro_case:", inspect.signature(fn))
        out = call(fn, number_of_stages=3, water_recovery=rec_target, Cin=c_in,
                   Qin=q_in / 3600.0, A_case=None, B_case=None, AB_Tradeoff=None, AB_gamma_factor=None,
                   A_fixed=None, B_fixed=None, permeate_quality_limit=None, has_CP=True)
        m = out[0] if isinstance(out, tuple) else out
        sec = val(m.fs.costing.specific_energy_consumption)
        lcow = val(m.fs.costing.LCOW)
        L(f"  [WATERTAP] SEC={sec:.2f} kWh/m3 LCOW={lcow:.2f} (cek display dari WaterTAP untuk P tiap stage)")
        rec("LSRRO", sumber="WATERTAP", Q_m3h=q_in * (1 - rec_target), TDS_gL=LS_BRINE_GL, SEC_kWh_m3=sec, LCOW=lcow)
    except Exception:
        L("  LSRRO error:\n" + traceback.format_exc())
        rec("LSRRO", sumber="FALLBACK", Q_m3h=q_in * (1 - rec_target), TDS_gL=LS_BRINE_GL)
    return q_in * (1 - rec_target), LS_BRINE_GL

# ---------------- 4. MVC ----------------
def stage_mvc(q_in, c_in):
    L("== MVC ==")
    kg_s = q_in * (RHO + 0.75 * c_in) / 3600.0 if False else q_in * (1000 + 0.7 * c_in) / 3600.0
    x = c_in / 1000.0 / (1000 + 0.7 * c_in) * 1000.0
    try:
        mv = load(["watertap.flowsheets.mvc.mvc_single_stage", "watertap.examples.flowsheets.mvc.mvc_single_stage"])
        L("  signature set_operating_conditions:", inspect.signature(mv.set_operating_conditions))
        m = mv.build()
        mv.calculate_scaling_factors(m)
        call(mv.set_operating_conditions, m=m, feed_flow=kg_s, feed_tds=x, tds=x, flow_mass=kg_s)
        mv.add_Q_ext(m, time_point=m.fs.config.time)
        mv.initialize_system(m)
        mv.scale_costs(m)
        from watertap.core.solvers import get_solver
        get_solver().solve(m)
        sec = val(m.fs.costing.specific_energy_consumption)
        L(f"  [WATERTAP] SEC={sec:.2f} kWh/m3 distilat")
        rec("MVC", sumber="WATERTAP", Q_m3h=q_in, TDS_gL=c_in, SEC_kWh_m3=sec)
    except Exception:
        L("  MVC error:\n" + traceback.format_exc())
        rec("MVC", sumber="FALLBACK", Q_m3h=q_in, TDS_gL=c_in, SEC_kWh_m3=25.68)

if __name__ == "__main__":
    import platform
    L("python", sys.version.split()[0], platform.platform())
    q1, c1 = stage_nf()
    q2, c2 = stage_swro(q1, c1)
    q3, c3 = stage_lsrro(q2, c2)
    stage_mvc(q3, c3)
    keys = ["stage", "sumber", "Q_m3h", "TDS_gL", "P_bar", "SEC_kWh_m3", "LCOW", "produk_m3h"]
    with open("chain_hasil.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    open("chain_log.txt", "w").write("\n".join(log))
    L("selesai -> chain_hasil.csv, chain_log.txt")
