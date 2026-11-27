"""
Model screening: air laut -> SWRO -> (UHPRO / OARO / LSRRO) -> evaporasi/kristalisasi -> garam NaCl
Bukan pengganti WaterTAP. Fisika membran HANYA dihitung untuk SWRO dan UHPRO.
OARO dan LSRRO hanya diberi target konsentrasi dari literatur (energi membran TIDAK dihitung).
Semua angka bertanda ASUMSI harus Anda ganti dengan data lokasi/vendor Anda.
"""
import numpy as np
from scipy.optimize import brentq

# ---------------- ASUMSI (ubah di sini) ----------------
SALT_TARGET_T_YR   = 50_000   # ton NaCl/tahun (ASUMSI placeholder)
HOURS_YR           = 8000
TDS_SW             = 0.035    # fraksi massa TDS air laut
NACL_SHARE_TDS     = 0.777    # NaCl dalam TDS air laut (~27.2 dari 35 g/kg)
NACL_YIELD         = 0.80     # NaCl yang jadi kristal (sisanya di bittern) ASUMSI
W_SAT              = 0.264    # fraksi massa NaCl jenuh (~26.4%)
SWRO_RECOVERY      = 0.45
P_MARGIN_BAR       = 8.0      # P operasi = pi_brine_keluar + margin (driving force + drop tekanan)
P_MAX_UHPRO        = 120.0    # bar
ETA_PUMP           = 0.85
ETA_ERD            = 0.96     # pressure exchanger
MVC_KWH_PER_M3     = 22.0     # listrik MVC per m3 air diuapkan (ASUMSI)
NET_EVAP_M_YR      = 1.2      # penguapan netto tambak, m/tahun (ASUMSI sangat tergantung lokasi)
BRINE_EVAP_FACTOR  = 0.75     # penguapan brine pekat vs air tawar
T_K                = 298.15
# Target konsentrasi dari literatur (g/L), BUKAN hasil model:
OARO_TARGET_GL     = 125      # Peters & Hankins (Oxford)
LSRRO_TARGET_GL    = 170      # prototipe UHP-LSRRO (Schiesser dkk.)

# ---------------- Termodinamika NaCl (Pitzer, 25 C) ----------------
M_NACL = 58.44
def phi(m):
    A, b, a, b0, b1, c = 0.3915, 1.2, 2.0, 0.0765, 0.2664, 0.00127
    s = np.sqrt(m)
    return 1 - A*s/(1+b*s) + m*(b0 + b1*np.exp(-a*s)) + m*m*c

def m_from_w(w):                       # mol/kg pelarut
    return (w/M_NACL)/(1-w)*1000.0

def pi_bar(w):                         # tekanan osmotik, bar
    m = m_from_w(w)
    return phi(m)*2*m*0.997*0.083145*T_K

def rho(w):                            # kg/m3 (korelasi sederhana)
    return 997.0 + 750.0*w

def gl_to_w(gl):
    return brentq(lambda w: w*rho(w) - gl, 1e-4, 0.30)   # g/L = kg/m3

def w_to_gl(w):
    return w*rho(w)

# ---------------- Energi tahap RO dengan PX ----------------
def e_stage_kwh_per_m3_feed(P, r):
    return 0.02778*P*(r + (1-r)*(1-ETA_ERD))/ETA_PUMP

# ---------------- Skema ----------------
def run():
    salt_per_tds = NACL_SHARE_TDS*NACL_YIELD
    tds_t_yr  = SALT_TARGET_T_YR/salt_per_tds
    intake_t  = tds_t_yr/TDS_SW                      # ton air laut/tahun
    intake_m3 = intake_t*1000/rho(TDS_SW)            # m3/tahun
    print(f"Basis: {SALT_TARGET_T_YR:,} t NaCl/th -> intake {intake_m3/HOURS_YR:,.0f} m3/jam, TDS {tds_t_yr:,.0f} t/th\n")

    def evap(w_brine):
        """m3 air yang harus diuapkan per tahun sampai kristalisasi (basis massa, 1 m3 ~ 1 t)."""
        water_in = tds_t_yr*(1-w_brine)/w_brine
        xtal     = SALT_TARGET_T_YR
        left_sol = tds_t_yr - xtal
        water_left = left_sol*(1-W_SAT)/W_SAT
        return water_in - water_left

    rows = []
    # 0) Tanpa membran
    rows.append(("0 Air laut langsung", TDS_SW, 0.0, None))
    # A) SWRO saja
    w1 = TDS_SW/(1-SWRO_RECOVERY)
    P1 = pi_bar(w1) + P_MARGIN_BAR
    e1 = e_stage_kwh_per_m3_feed(P1, SWRO_RECOVERY)          # per m3 intake
    rows.append(("A SWRO", w1, e1*intake_m3, P1))
    # B) SWRO + UHPRO
    w_max = brentq(lambda w: pi_bar(w) - (P_MAX_UHPRO-P_MARGIN_BAR), 0.05, 0.30)
    w_max = min(w_max, W_SAT)
    r2 = 1 - w1/w_max
    vol_feed2_frac = (1-SWRO_RECOVERY)*rho(TDS_SW)/rho(w1)   # m3 umpan tahap2 per m3 intake (pendekatan)
    e2 = e_stage_kwh_per_m3_feed(P_MAX_UHPRO, r2)*vol_feed2_frac
    rows.append(("B SWRO+UHPRO(120 bar)", w_max, (e1+e2)*intake_m3, P_MAX_UHPRO))
    # C/D) target literatur (energi membran tidak dihitung)
    rows.append(("C SWRO+OARO (target lit.)", gl_to_w(OARO_TARGET_GL), None, None))
    rows.append(("D SWRO+LSRRO (target lit.)", gl_to_w(LSRRO_TARGET_GL), None, None))

    hdr = f"{'Skema':30s}{'Brine g/L':>10s}{'Evap m3/t NaCl':>16s}{'Energi membran kWh/t':>22s}{'Energi MVC kWh/t':>18s}{'Luas tambak ha':>16s}"
    print(hdr); print("-"*len(hdr))
    for name, w, e_mem, P in rows:
        ev = evap(w)
        ev_per_t = ev/SALT_TARGET_T_YR
        mem = f"{e_mem/SALT_TARGET_T_YR:,.0f}" if e_mem is not None else "n/a"
        mvc = f"{ev_per_t*MVC_KWH_PER_M3:,.0f}"
        area = ev/(NET_EVAP_M_YR*BRINE_EVAP_FACTOR)/1e4
        print(f"{name:30s}{w_to_gl(w):10.0f}{ev_per_t:16.1f}{mem:>22s}{mvc:>18s}{area:16,.0f}")
    print(f"\nSWRO: brine {w_to_gl(w1):.0f} g/L, P={P1:.0f} bar, SEC {e1:.2f} kWh/m3 umpan")
    print(f"UHPRO: brine maks {w_to_gl(w_max):.0f} g/L (pi={pi_bar(w_max):.0f} bar), r tahap2={r2:.2f}, "
          f"SEC {e2/vol_feed2_frac/ (r2) :.1f} kWh/m3 permeat tahap2")
    print(f"Cek: pi(35 g/kg)={pi_bar(TDS_SW):.1f} bar (air laut nyata ~27 bar)")

if __name__ == "__main__":
    run()
