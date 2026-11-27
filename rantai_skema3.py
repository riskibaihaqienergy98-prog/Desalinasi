"""
rantai_skema3.py : neraca konsisten  Air laut -> NF -> SWRO -> LSRRO -> MVC/kristalisasi -> NaCl
Basis: 500.000 t NaCl/tahun (diasumsikan tpy), 8000 jam/tahun.
Sumber angka:
  - NF, SWRO: model screening ini (BUKAN WaterTAP). Penolakan ion NF = ASUMSI, ganti dengan data membran Anda.
  - LSRRO: hasil WaterTAP 1.8.0 (3 tahap, umpan 66 g/L, recovery 61%): SEC 9,86 kWh/m3 produk, brine 167,2 g/L,
           produk 0,498 g/L, brine 39,2% dari umpan.
  - MVC  : hasil WaterTAP 1.8.0 (umpan 153 g/kg, brine 263,8 g/kg): SEC 25,68 kWh/m3 distilat.
"""
import sys; sys.path.insert(0, "/home/claude")
from screening_garam import pi_bar, gl_to_w, w_to_gl, e_stage_kwh_per_m3_feed, P_MARGIN_BAR, HOURS_YR

# ---------- DATA AIR LAUT (mg/L) ----------
Na, K, Ca, Mg, SO4, HCO3 = 7106, 272, 316, 1013, 2395, 154
EQ = dict(Na=22.99, K=39.10, Ca=20.04, Mg=12.15, SO4=48.03, HCO3=61.02, Cl=35.45)   # g/eq
Cl = (Na/EQ["Na"] + K/EQ["K"] + Ca/EQ["Ca"] + Mg/EQ["Mg"] - SO4/EQ["SO4"] - HCO3/EQ["HCO3"])*EQ["Cl"]  # charge balance
feed = dict(Na=Na, K=K, Ca=Ca, Mg=Mg, SO4=SO4, HCO3=HCO3, Cl=Cl)

# ---------- ASUMSI ----------
SALT_T_YR    = 500_000
NF_REC       = 0.75
NF_REJ       = dict(Na=0.10, K=0.10, Ca=0.85, Mg=0.90, SO4=0.97, HCO3=0.50)   # ASUMSI
NF_P_BAR     = 35.0
SW_BRINE_GL  = 66.0                 # batas tekanan SWRO ~62 bar
# WaterTAP LSRRO (3 tahap)
LS_SEC       = 9.86                 # kWh/m3 produk
LS_PROD_FRAC = 2.2/3.6              # fraksi volume jadi produk
LS_BRINE_GL  = 167.2
LS_NACL_LOSS = (2.2*0.498)/(3.6*66.0)   # fraksi garam hilang ke produk LSRRO
# WaterTAP MVC
MVC_SEC      = 25.68                # kWh/m3 distilat (sampai kejenuhan; kristalisasi diasumsikan SEC sama = batas bawah)
W_SAT        = 0.264
# Kemurnian
TARGET_IMP   = 0.0005               # Mg dan Ca <= 0,05% masing-masing (asumsi)
ADHERE       = 0.02                 # fraksi mother liquor menempel di kristal setelah sentrifus/cuci (ASUMSI)
LIQ_NACL     = 0.22                 # fraksi NaCl dalam mother liquor/bittern (pengaruh MgCl2)

def nacl_from_na(na): return na*58.44/22.99

# ---------- NF ----------
perm = {i: feed[i]*(1-NF_REJ[i]) for i in NF_REJ}
cat = perm["Na"]/EQ["Na"] + perm["K"]/EQ["K"] + perm["Ca"]/EQ["Ca"] + perm["Mg"]/EQ["Mg"]
an  = perm["SO4"]/EQ["SO4"] + perm["HCO3"]/EQ["HCO3"]
perm["Cl"] = (cat-an)*EQ["Cl"]                         # elektronetral
tds_perm = sum(perm.values())/1000                     # g/L
nacl_feed_gl = nacl_from_na(Na)/1000
nacl_perm_gl = nacl_from_na(perm["Na"])/1000
nacl_rec_nf  = NF_REC*perm["Na"]/Na                    # NaCl ke permeat NF

# ---------- kemurnian & yield ----------
def liquor_ratio(ion_perm):                            # ton mother liquor per ton kristal NaCl
    return (ion_perm/1000/nacl_perm_gl)/(TARGET_IMP/ADHERE)
L_nf   = max(liquor_ratio(perm["Mg"]), liquor_ratio(perm["Ca"]))
L_raw  = max(liquor_ratio(Mg), liquor_ratio(Ca))
Y_nf   = 1/(1+L_nf*LIQ_NACL)
Y_raw  = 1/(1+L_raw*LIQ_NACL)

# ---------- aliran NaCl mundur dari target ----------
nacl_evap   = SALT_T_YR/Y_nf                           # t/th ke evaporator/kristaliser
nacl_ls_in  = nacl_evap/(1-LS_NACL_LOSS)               # t/th NaCl di umpan LSRRO = di brine SWRO = di permeat NF
nacl_intake = nacl_ls_in/nacl_rec_nf

intake_m3   = nacl_intake*1000/nacl_feed_gl/1000*1000/1000   # t / (kg/m3 -> t/m3)
intake_m3   = nacl_intake/(nacl_feed_gl/1000)                # m3/th  (g/L -> t/m3 = /1000)
nf_perm_m3  = intake_m3*NF_REC

# ---------- SWRO ----------
r1       = 1 - tds_perm/SW_BRINE_GL
P1       = pi_bar(gl_to_w(SW_BRINE_GL)) + P_MARGIN_BAR
sw_brine = nf_perm_m3*(1-r1)

# ---------- LSRRO ----------
ls_prod  = sw_brine*LS_PROD_FRAC
ls_brine = sw_brine*(1-LS_PROD_FRAC)

# ---------- evaporasi (massa; 1 m3 ~ rho t) ----------
S_tds    = nacl_evap/ (nacl_perm_gl/tds_perm)          # t TDS (NaCl-eq) masuk MVC
w_in     = gl_to_w(LS_BRINE_GL)
water_in = S_tds*(1-w_in)/w_in
water_sat= S_tds*(1-W_SAT)/W_SAT
ev_mvc   = water_in-water_sat                          # sampai kejenuhan
liq_water= (S_tds-SALT_T_YR)*(1-W_SAT)/W_SAT
ev_xtal  = water_sat-liq_water                         # kristalisasi
ev_ui_alt= ev_mvc*(19.83/40)/(1-w_in/W_SAT)            # sensitivitas: debit distilat yg ditampilkan UI

# ---------- energi ----------
E_nf  = e_stage_kwh_per_m3_feed(NF_P_BAR, NF_REC)*intake_m3
E_sw  = e_stage_kwh_per_m3_feed(P1, r1)*nf_perm_m3
E_ls  = LS_SEC*ls_prod
E_mvc = MVC_SEC*ev_mvc
E_xt  = MVC_SEC*ev_xtal
tot   = E_nf+E_sw+E_ls+E_mvc+E_xt
pt    = lambda e: e/SALT_T_YR

h = lambda v: v/HOURS_YR
print("=== ION per tahap (mg/L) ===")
print(f"{'ion':6s}{'air laut':>10s}{'permeat NF':>12s}")
for i in ("Na","K","Ca","Mg","Cl","SO4","HCO3"):
    print(f"{i:6s}{feed[i]:10,.0f}{perm[i]:12,.0f}")
print(f"TDS ion: air laut {sum(feed.values())/1000:.1f} g/L | permeat NF {tds_perm:.1f} g/L (laporan TDS user 30,3 g/L tak cocok dgn jumlah ion; perlu klorida terukur)\n")

print("=== KEMURNIAN (target Mg & Ca <= 0,05%) ===")
print(f"Mg/NaCl: air laut {Mg/1000/nacl_feed_gl*100:.2f}% -> setelah NF {perm['Mg']/1000/nacl_perm_gl*100:.2f}%")
print(f"Ca/NaCl: air laut {Ca/1000/nacl_feed_gl*100:.2f}% -> setelah NF {perm['Ca']/1000/nacl_perm_gl*100:.2f}%")
print(f"Yield kristal akibat purge bittern: tanpa NF {Y_raw*100:.0f}% | dengan NF {Y_nf*100:.0f}%  (asumsi liquor menempel {ADHERE*100:.0f}%)\n")

print("=== NERACA ALIRAN (m3/jam) ===")
print(f"Intake air laut          : {h(intake_m3):8,.0f}")
print(f"NF permeat / konsentrat  : {h(nf_perm_m3):8,.0f} / {h(intake_m3-nf_perm_m3):,.0f}   (NaCl hilang ke konsentrat NF {100*(1-nacl_rec_nf):.0f}%)")
print(f"SWRO brine @{SW_BRINE_GL:.0f} g/L     : {h(sw_brine):8,.0f}   (r={r1:.2f}, P={P1:.0f} bar)")
print(f"LSRRO produk / brine     : {h(ls_prod):8,.0f} / {h(ls_brine):,.0f} @ {LS_BRINE_GL} g/L")
print(f"MVC distilat (s/d jenuh) : {h(ev_mvc):8,.0f}   (alt. dari angka UI: {h(ev_ui_alt):,.0f})")
print(f"Kristalisasi (air uap)   : {h(ev_xtal):8,.0f}\n")

print("=== ENERGI LISTRIK (kWh per ton NaCl) ===")
for n, e, src in (("NF", E_nf, "screening"), ("SWRO", E_sw, "screening"), ("LSRRO", E_ls, "WaterTAP"),
                  ("MVC s/d jenuh", E_mvc, "WaterTAP SEC"), ("Kristalisasi", E_xt, "SEC MVC, batas bawah")):
    print(f"{n:16s}{pt(e):8,.0f}   ({src})")
print(f"{'TOTAL':16s}{pt(tot):8,.0f}   | daya rata-rata {tot/HOURS_YR/1000:,.1f} MW")
print(f"Sensitivitas debit distilat UI: MVC {pt(MVC_SEC*ev_ui_alt):,.0f} kWh/t (bukan {pt(E_mvc):,.0f})")
