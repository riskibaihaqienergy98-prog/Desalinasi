"""
skema3_gabungan.py - SATU FILE MANDIRI (tanpa file lain).
Neraca rantai: Air laut -> NF -> SWRO -> LSRRO -> MVC/kristalisasi -> NaCl, 500.000 t/tahun.
Butuh: numpy, scipy. Jalankan: python skema3_gabungan.py
Angka LSRRO dan MVC berasal dari simulasi WaterTAP 1.8.0; NF dan SWRO dari model screening (asumsi di bagian atas).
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


# ================= RANTAI SKEMA 3 =================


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
