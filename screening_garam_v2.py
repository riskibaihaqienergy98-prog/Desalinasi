"""
Screening v2: air laut lokasi user -> NF -> SWRO -> (UHPRO | LSRRO target lit.) -> evaporasi/kristalisasi -> NaCl
Target: 500.000 ton NaCl/tahun (diasumsikan 'tpy'; 500.000 tph tidak masuk akal).
Fisika membran hanya untuk NF/SWRO/UHPRO (kasar). Semua ASUMSI ditandai.
"""
import sys; sys.path.insert(0, "/home/claude")
from screening_garam import pi_bar, rho, gl_to_w, w_to_gl, e_stage_kwh_per_m3_feed, W_SAT, P_MARGIN_BAR, \
    P_MAX_UHPRO, MVC_KWH_PER_M3, NET_EVAP_M_YR, BRINE_EVAP_FACTOR, HOURS_YR
from scipy.optimize import brentq

# ---- DATA USER (mg/L) ----
Na, K, Ca, Mg, SO4, HCO3, TDS = 7106, 272, 316, 1013, 2395, 154, 30287
nacl_gl   = Na*58.44/22.99/1000            # g/L NaCl dari Na terukur
cl_cb     = (Na/22.99 + K/39.10 + Ca/20.04 + Mg/12.15 - SO4/48.03 - HCO3/61.02)*35.45   # Cl by charge balance (mg/L)
ion_sum   = Na+K+Ca+Mg+SO4+HCO3+cl_cb

# ---- ASUMSI ----
SALT_T_YR   = 500_000          # t NaCl produk /tahun (ASUMSI: tpy)
NF_REC      = 0.75             # recovery NF (sulfat-removal)
NF_NACL_PASS= 0.90             # NaCl permeat / NaCl umpan (konsentrasi)
NF_P_BAR    = 35.0
CRYST_YIELD = 0.85             # NaCl masuk kristaliser yang jadi produk (sisanya bittern)
UHPRO_USED  = True

print(f"NaCl dari Na terukur: {nacl_gl:.1f} g/L | Cl charge-balance: {cl_cb:,.0f} mg/L | jumlah ion: {ion_sum:,.0f} mg/L vs TDS lapor {TDS:,} mg/L")
print(f"NaCl/TDS = {nacl_gl*1000/TDS:.2f} (air laut standar 0,78)\n")

# aliran NaCl
nacl_to_evap   = SALT_T_YR/CRYST_YIELD                       # t/th masuk evaporator/kristaliser
nacl_intake    = nacl_to_evap/(NF_REC*NF_NACL_PASS)          # t/th NaCl di umpan NF
intake_m3_yr   = nacl_intake/ (nacl_gl/1000)                 # m3/th
print(f"Intake air laut: {intake_m3_yr/HOURS_YR:,.0f} m3/jam  ({intake_m3_yr/1e6:,.1f} juta m3/th), NaCl hilang ke konsentrat NF: {(1-NF_REC*NF_NACL_PASS)*100:.0f}%\n")

# NF
e_nf = e_stage_kwh_per_m3_feed(NF_P_BAR, NF_REC)*intake_m3_yr          # kWh/th
nf_perm_m3 = intake_m3_yr*NF_REC
c_perm_gl  = (nacl_gl + K*0.001)*NF_NACL_PASS                           # g/L ~ NaCl-ekuivalen (Mg/Ca/SO4 ditahan)
w_p        = gl_to_w(c_perm_gl)
print(f"NF: permeat {nf_perm_m3/HOURS_YR:,.0f} m3/jam, ~{c_perm_gl:.1f} g/L; konsentrat {(intake_m3_yr-nf_perm_m3)/HOURS_YR:,.0f} m3/jam (kaya Mg, SO4, Ca)")

# SWRO
w_sw  = gl_to_w(66.0)                                  # brine SWRO ~66 g/L (batas tekanan ~62 bar)
r1    = 1 - w_p/w_sw
P1    = pi_bar(w_sw)+P_MARGIN_BAR
e_sw  = e_stage_kwh_per_m3_feed(P1, r1)*nf_perm_m3
sw_brine_m3 = nf_perm_m3*(1-r1)
print(f"SWRO: r={r1:.2f}, P={P1:.0f} bar, brine {sw_brine_m3/HOURS_YR:,.0f} m3/jam @66 g/L")

# UHPRO
w_max = brentq(lambda w: pi_bar(w)-(P_MAX_UHPRO-P_MARGIN_BAR), 0.05, 0.30)
r2    = 1 - w_sw/w_max
e_uh  = e_stage_kwh_per_m3_feed(P_MAX_UHPRO, r2)*sw_brine_m3
print(f"UHPRO: brine {w_to_gl(w_max):.0f} g/L, r={r2:.2f}, SEC permeat {e_stage_kwh_per_m3_feed(P_MAX_UHPRO,r2)/r2:.1f} kWh/m3\n")

def evap(w_brine):
    S = nacl_to_evap/0.985                      # TDS ~NaCl-eq masuk evaporator (t/th)
    water_in = S*(1-w_brine)/w_brine
    left = (S-SALT_T_YR)*(1-W_SAT)/W_SAT
    return water_in-left

print(f"{'Skema':34s}{'Brine g/L':>10s}{'Evap m3/t':>11s}{'Membran kWh/t':>15s}{'MVC kWh/t':>11s}{'Tambak ha':>11s}")
for name,w,e_mem in [("A NF+SWRO", w_sw, e_nf+e_sw),
                     ("B NF+SWRO+UHPRO", w_max, e_nf+e_sw+e_uh),
                     ("D NF+SWRO+LSRRO (target 170 g/L)", gl_to_w(170), None)]:
    ev=evap(w)
    area=ev/(NET_EVAP_M_YR*BRINE_EVAP_FACTOR)/1e4
    m=f"{e_mem/SALT_T_YR:,.0f}" if e_mem else "n/a"
    print(f"{name:34s}{w_to_gl(w):10.0f}{ev/SALT_T_YR:11.1f}{m:>15s}{ev/SALT_T_YR*MVC_KWH_PER_M3:11,.0f}{area:11,.0f}")

# kemurnian: rasio pengotor/NaCl di umpan vs target
print("\nPengotor/NaCl di air laut: Mg %.2f%%, Ca %.2f%%, SO4 %.1f%%  | target produk: Mg<=0.05%%, Ca<=0.05%%" %
      (Mg/ (nacl_gl*1000)*100, Ca/(nacl_gl*1000)*100, SO4/(nacl_gl*1000)*100))
