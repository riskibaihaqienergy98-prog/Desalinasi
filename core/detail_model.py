"""Nilai detail model WaterTAP per tahap untuk Excel perhitungan equipment.

Dipanggil setelah tiap tahap rantai ter-solve (core/rantai.py::_baca_hasil). Hanya mengambil
±100 angka per tahap (bukan seluruh model) agar ringan, juga saat parameter sweep.
Semua nilai pada BASIS MODEL WaterTAP (debit acuan); dikalikan faktor_skala di Excel.
"""
from __future__ import annotations

from typing import Any

ION_NF = ("Na_+", "K_+", "Ca_2+", "Mg_2+", "SO4_2-", "HCO3_-", "Cl_-")
DIDUKUNG = ("NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT")


def _val(x, alt=None):
    from pyomo.environ import value

    try:
        return float(value(x))
    except Exception:
        return alt


def _prop(blok, nama: str, *idx, alt=None):
    """Nilai properti hanya bila sudah dibangun (properti on-demand yang belum di-solve diabaikan)."""
    if hasattr(blok, "is_property_constructed") and not blok.is_property_constructed(nama):
        return alt
    komp = getattr(blok, nama)
    return _val(komp[idx] if idx else komp, alt)


def _mg_L(x):
    from pyomo.environ import units as pyunits
    from pyomo.environ import value

    try:
        return float(value(pyunits.convert(x, to_units=pyunits.mg / pyunits.L)))
    except Exception:
        return None


def detail_tahap(model_id: str, fs) -> dict[str, Any] | None:
    if model_id in ZO:
        return _zo(fs)
    fungsi = {"NF_LAUT": _nf, "RO_PX": _ro, "LSRRO": _lsrro, "OARO": _oaro, "MVC": _mvc, "KRISTAL_WT": _kristal}.get(model_id)
    return fungsi(fs) if fungsi else None


# ------------------------------------------------------------ zero-order
ZO = ("KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO")


def _ke(x, satuan) -> float | None:
    from pyomo.environ import units as pyunits
    from pyomo.environ import value

    try:
        return float(value(pyunits.convert(x, to_units=satuan)))
    except Exception:
        return None


def _faktor_mata_uang(param, c) -> float:
    """Faktor konversi mata uang parameter (mis. USD_2014/gal) ke mata uang dasar costing: CEPCI dasar / CEPCI tahun data."""
    import re

    from pyomo.environ import units as pyunits
    from pyomo.environ import value

    m = re.search(r"USD_(\d{4})", str(pyunits.get_units(param)))
    if not m:
        return 1.0
    return float(value(pyunits.convert(1 * getattr(pyunits, f"USD_{m.group(1)}"), to_units=c.base_currency)))


def _tp(tech, nama: str, sub):
    """Parameter teknologi ZO (Var berindeks subtipe proses)."""
    v = getattr(tech, nama)
    return v[sub] if v.is_indexed() else v


def _zo(fs) -> dict:
    from pyomo.environ import units as u

    from core.model_zo import UNIT_ZO, unit_dalam

    c = fs.costing
    m3_jam = u.m**3 / u.hr
    unit = []
    for (nama, kelas, sub, label), b in zip(UNIT_ZO[fs.model_zo], unit_dalam(fs)):
        sb = b.properties_in[0] if hasattr(b, "properties_in") else b.properties[0]
        bc = b.costing
        d = {"nama": nama, "kelas": kelas, "label": label, "Qin": _ke(sb.flow_vol, m3_jam), "rho": _val(sb.dens_mass),
             "C": _val(bc.capital_cost), "W": _val(b.electricity[0]), "fakt": _val(bc.cost_factor),
             "mw": _val(sb.flow_mass_comp["H2O"]) * 3600, "ms": _val(sb.flow_mass_comp["tds"]) * 3600,
             "mss": _val(sb.flow_mass_comp["tss"]) * 3600}
        tech = getattr(c, b._tech_type) if hasattr(c, b._tech_type) else None
        sub = b.config.process_subtype
        if kelas == "CoagulationFlocculationZO":
            d.update({
                "dA": _ke(b.alum_dose, u.mg / u.L), "dP": _ke(b.polymer_dose, u.mg / u.L),
                "rA": _val(b.alum_ratio_in_solution), "rP": _val(b.polymer_ratio_in_solution),
                "rhoA": _val(b.alum_solution_density), "rhoP": _val(b.polymer_solution_density),
                "head": _ke(b.chem_pump_head, u.m), "eta": _val(b.eta_chem_pump),
                "trm": _ke(b.rapid_mix_retention_time, u.s), "tfl": _ke(b.floc_retention_time, u.min),
                "nrm": _val(b.num_rapid_mixers), "nfl": _val(b.num_floc_mixers),
                "prm": _val(b.num_rapid_mix_processes), "pfl": _val(b.num_floc_processes),
                "pco": _val(b.num_coag_processes), "pfi": _val(b.num_floc_injection_processes),
                "Grm": _val(b.velocity_gradient_rapid_mix), "Gfl": _val(b.velocity_gradient_floc),
                "mu": _val(b.properties[0].visc_d),
                "Vrm": _val(b.rapid_mix_basin_vol), "Vfl": _val(b.floc_basin_vol),
                "mA": _val(b.alum_flow_mass) * 3600, "mP": _val(b.polymer_flow_mass) * 3600,
                "Wrm": _val(b.power_rapid_mix), "Wfl": _val(b.power_floc),
                "WA": _val(b.power_alum_addition), "WP": _val(b.power_polymer_addition),
                "hA": _ke(c.alum_cost, c.base_currency / u.kg), "hP": _ke(c.polymer_cost, c.base_currency / u.kg),
            })
            for kunci, par in zip("ABCDEFGH", ("capital_mix_a_parameter", "capital_mix_b_parameter",
                                               "capital_floc_a_parameter", "capital_floc_b_parameter",
                                               "capital_coag_inj_a_parameter", "capital_coag_inj_b_parameter",
                                               "capital_floc_inj_a_parameter", "capital_floc_inj_b_parameter")):
                d[f"k{kunci}"] = _val(_tp(tech, par, sub))
            d["fx"] = _faktor_mata_uang(_tp(tech, "capital_mix_b_parameter", sub), c)       # USD_2007 -> USD_2018
            d.update({"Crm": _ke(bc.cost_rapid_mix, c.base_currency), "Cfl": _ke(bc.cost_floc, c.base_currency),
                      "Cco": _ke(bc.cost_coag_inj, c.base_currency), "Cfi": _ke(bc.cost_floc_inj, c.base_currency)})
        elif kelas == "ChemicalAdditionZO":
            d.update({
                "dosis": _ke(b.chemical_dosage, u.mg / u.L), "ratio": _val(b.ratio_in_solution),
                "rhoL": _val(b.solution_density), "mC": _val(b.chemical_flow_mass) * 3600,
                "QL": _ke(b.chemical_flow_vol[0], u.L / u.hr), "lift": _ke(b.lift_height, u.ft),
                "ep": _val(b.eta_pump), "em": _val(b.eta_motor),
                "kA": _val(_tp(tech, "capital_a_parameter", sub)), "kB": _val(_tp(tech, "capital_b_parameter", sub)),
                "fx": _faktor_mata_uang(_tp(tech, "capital_a_parameter", sub), c), "harga": _ke(c.component(f"{sub}_cost"), c.base_currency / u.kg),
            })
        else:
            d.update({
                "r": _val(b.recovery_frac_mass_H2O[0]), "Rtss": _val(b.removal_frac_mass_comp[0, "tss"]),
                "Rtds": _val(b.removal_frac_mass_comp[0, "tds"]), "Ein": _val(b.energy_electric_flow_vol_inlet),
                "kA": _val(_tp(tech, "capital_a_parameter", sub)), "kB": _val(_tp(tech, "capital_b_parameter", sub)),
                "Qref": _ke(_tp(tech, "reference_state", sub), m3_jam),
                "fx": _faktor_mata_uang(_tp(tech, "capital_a_parameter", sub), c),
                "mwt": _val(b.properties_treated[0].flow_mass_comp["H2O"]) * 3600,
                "mwb": _val(b.properties_byproduct[0].flow_mass_comp["H2O"]) * 3600,
                "msst": _val(b.properties_treated[0].flow_mass_comp["tss"]) * 3600,
            })
        unit.append(d)
    g = {n: _val(getattr(c, n)) for n in ("land_cost_percent_FCI", "working_capital_percent_FCI", "salaries_percent_FCI",
                                          "benefit_percent_of_salary", "maintenance_costs_percent_FCI",
                                          "laboratory_fees_percent_FCI", "insurance_and_taxes_percent_FCI",
                                          "utilization_factor", "TPEC", "TIC")}
    p, w = fs.produk.properties[0], fs.limbah.properties[0] if hasattr(fs, "limbah") else None
    return {
        "unit": unit, "glob": g, "rho": unit[0]["rho"],
        "Cagg": _val(c.aggregate_capital_cost), "TCC": _val(c.total_capital_cost), "TOC": _val(c.total_operating_cost),
        "flow": {f: _val(v) for f, v in c.aggregate_flow_costs.items()}, "W": _val(c.aggregate_flow_electricity),
        "Qp": _ke(p.flow_vol, m3_jam), "Qw": _ke(w.flow_vol, m3_jam) if w is not None else 0.0,
        "tss_p": _mg_L(p.conc_mass_comp["tss"]),
    }


# ------------------------------------------------------------------- NF
def _nf(fs) -> dict:
    nf, pump, c = fs.NF.nfUnit, fs.NF.pump, fs.costing
    fp, pp, dp = fs.feed.properties[0], fs.product.properties[0], fs.disposal.properties[0]
    ion = {}
    for j in ION_NF:
        mw = _val(fs.properties.mw_comp[j])
        ion[j] = {"rej": _val(nf.rejection_observed_phase_comp[0, "Liq", j]),
                  "rint": _val(nf.rejection_intrinsic_phase_comp[0, "Liq", j]),
                  "mp": _val(pp.flow_mol_phase_comp["Liq", j]) * mw}
    return {
        "Qf": _prop(fp, "flow_vol_phase", "Liq"), "Qp": _prop(pp, "flow_vol_phase", "Liq"),
        "Qr": _prop(dp, "flow_vol_phase", "Liq"), "rho": _prop(fp, "dens_mass_phase", "Liq", alt=1000.0),
        "Rv": _val(nf.recovery_vol_phase[0, "Liq"]),
        "P": _val(pump.control_volume.properties_out[0].pressure) / 1e5,
        "Pin": _val(pump.control_volume.properties_in[0].pressure) / 1e5,
        "eta": _val(pump.efficiency_pump[0]), "T": _val(fp.temperature) - 273.15,
        "rp": _val(nf.radius_pore) * 1e9, "dx": _val(nf.membrane_thickness_effective) * 1e9,
        "Xd": _val(nf.membrane_charge_density[0]),
        "mu": _val(fs.properties.visc_d_phase["Liq"], 1e-3) if hasattr(fs.properties, "visc_d_phase") else 1e-3,
        "area": _val(nf.area), "W": _val(pump.work_mechanical[0]),
        "Hf": _mg_L(fp.total_hardness), "Hp": _mg_L(pp.total_hardness), "Hr": _mg_L(dp.total_hardness),
        "hm": _val(c.nanofiltration.membrane_cost), "frep": _val(c.nanofiltration.factor_membrane_replacement),
        "hdisp": _val(c.disposal_cost), "hp": _val(c.high_pressure_pump.unit_cost),
        "TIC": _val(c.TIC), "MLC": _val(c.maintenance_labor_chemical_factor),
        "C_pump": _val(pump.costing.capital_cost), "C_mem": _val(nf.costing.capital_cost),
        "ion": ion,
    }


# ------------------------------------------------------------------- SWRO + PX
def _ro(fs) -> dict:
    ro, c = fs.RO, fs.costing
    pin, pout, mp = ro.feed_side.properties_in[0], ro.feed_side.properties_out[0], ro.mixed_permeate[0]
    d = {
        "T": _val(pin.temperature) - 273.15, "R": _val(ro.recovery_mass_phase_comp[0, "Liq", "H2O"]),
        "P": _val(pin.pressure) / 1e5, "Pout": _val(pout.pressure) / 1e5, "Pp": _val(mp.pressure) / 1e5,
        "A": _val(ro.A_comp[0, "H2O"]) * 1000 * 3600 * 1e5, "B": _val(ro.B_comp[0, "NaCl"]) * 1000 * 3600,
        "CP0": _val(ro.feed_side.cp_modulus[0, 0.0, "NaCl"]), "CP1": _val(ro.feed_side.cp_modulus[0, 1.0, "NaCl"]),
        "eHP": _val(fs.P1.efficiency_pump[0]), "ePX": _val(fs.PXR.efficiency_pressure_exchanger[0]),
        "eBP": _val(fs.P2.efficiency_pump[0]),
        "hm": _val(c.reverse_osmosis.membrane_cost), "frep": _val(c.reverse_osmosis.factor_membrane_replacement),
        "hpx": _val(c.pressure_exchanger.unit_cost), "hp": _val(c.high_pressure_pump.unit_cost),
        "TIC": _val(c.TIC), "MLC": _val(c.maintenance_labor_chemical_factor),
        # pembanding
        "Qf": _prop(fs.feed.properties[0], "flow_vol_phase", "Liq"), "rhof": _prop(pin, "dens_mass_phase", "Liq"),
        "wf": _val(pin.mass_frac_phase_comp["Liq", "NaCl"]), "Cf": _prop(pin, "conc_mass_phase_comp", "Liq", "NaCl"),
        "mwp": _val(mp.flow_mass_phase_comp["Liq", "H2O"]), "msp": _val(mp.flow_mass_phase_comp["Liq", "NaCl"]),
        "Qp": _prop(mp, "flow_vol_phase", "Liq"), "Cp": _prop(mp, "conc_mass_phase_comp", "Liq", "NaCl"),
        "msb": _val(pout.flow_mass_phase_comp["Liq", "NaCl"]), "Qb": _prop(pout, "flow_vol_phase", "Liq"),
        "wb": _val(pout.mass_frac_phase_comp["Liq", "NaCl"]), "Cb": _prop(pout, "conc_mass_phase_comp", "Liq", "NaCl"),
        "Javg": _val(ro.flux_mass_phase_comp_avg[0, "Liq", "H2O"]), "area": _val(ro.area),
        "rej": _val(ro.rejection_phase_comp[0, "Liq", "NaCl"]), "split_hp": _val(fs.S1.split_fraction[0, "P1"]),
        "Ppx": _val(fs.PXR.feed_side.properties_out[0].pressure) / 1e5, "dPbp": _val(fs.P2.control_volume.deltaP[0]) / 1e5,
        "Whp": _val(fs.P1.work_mechanical[0]), "Wbp": _val(fs.P2.work_mechanical[0]),
        "C_hp": _val(fs.P1.costing.capital_cost), "C_bp": _val(fs.P2.costing.capital_cost),
        "C_px": _val(fs.PXR.costing.capital_cost), "C_mem": _val(ro.costing.capital_cost),
    }
    for x, s in ((0.0, "0"), (1.0, "1")):
        pi, ps = ro.feed_side.properties_interface[0, x], ro.permeate_side[0, x]
        d.update({f"Cm{s}": _prop(pi, "conc_mass_phase_comp", "Liq", "NaCl"), f"wm{s}": _val(pi.mass_frac_phase_comp["Liq", "NaCl"]),
                  f"pim{s}": (_prop(pi, "pressure_osm_phase", "Liq") or 0) / 1e5,
                  f"wp{s}": _val(ps.mass_frac_phase_comp["Liq", "NaCl"]), f"pip{s}": (_prop(ps, "pressure_osm_phase", "Liq") or 0) / 1e5,
                  f"Jw{s}": _val(ro.flux_mass_phase_comp[0, x, "Liq", "H2O"]), f"Js{s}": _val(ro.flux_mass_phase_comp[0, x, "Liq", "NaCl"])})
    return d


# ------------------------------------------------------------------- LSRRO
def _lsrro(fs) -> dict:
    c = fs.costing
    n = int(_val(fs.NumberOfStages))
    stage = []
    for i in range(1, n + 1):
        ro, pp = fs.ROUnits[i], fs.PrimaryPumps[i]
        s = {
            "r": _val(ro.recovery_mass_phase_comp[0, "Liq", "H2O"]), "s": _val(ro.recovery_mass_phase_comp[0, "Liq", "NaCl"]),
            "area": _val(ro.area), "P": _val(ro.inlet.pressure[0]) / 1e5, "Pret": _val(ro.retentate.pressure[0]) / 1e5,
            "A": _val(ro.A_comp[0, "H2O"]) * 1000 * 3600 * 1e5, "B": _val(ro.B_comp[0, "NaCl"]) * 1000 * 3600,
            "Wf": _val(ro.inlet.flow_mass_phase_comp[0, "Liq", "H2O"]), "Sf": _val(ro.inlet.flow_mass_phase_comp[0, "Liq", "NaCl"]),
            "Wp": _val(ro.permeate.flow_mass_phase_comp[0, "Liq", "H2O"]), "Sp": _val(ro.permeate.flow_mass_phase_comp[0, "Liq", "NaCl"]),
            "rej": _val(ro.rejection_phase_comp[0, "Liq", "NaCl"]), "J": _val(ro.flux_mass_phase_comp_avg[0, "Liq", "H2O"]),
            "pp_eta": _val(pp.efficiency_pump[0]), "pp_W": _val(pp.work_mechanical[0]), "pp_C": _val(pp.costing.capital_cost),
            "pp_Pin": _val(pp.inlet.pressure[0]) / 1e5, "C_mem": _val(ro.costing.capital_cost),
            "hm": _val(c.reverse_osmosis.membrane_cost if i == 1 else c.reverse_osmosis.high_pressure_membrane_cost),
        }
        if i >= 2:
            bp = fs.BoosterPumps[i]
            s.update({"bp_eta": _val(bp.efficiency_pump[0]), "bp_W": _val(bp.work_mechanical[0]), "bp_C": _val(bp.costing.capital_cost)})
        if i in fs.EnergyRecoveryDeviceSet:
            e = fs.EnergyRecoveryDevices[i]
            s.update({"erd_eta": _val(e.efficiency_pump[0]), "erd_W": _val(e.work_mechanical[0]), "erd_C": _val(e.costing.capital_cost),
                      "erd_Pout": _val(e.outlet.pressure[0]) / 1e5})
        stage.append(s)
    fp = fs.feed.properties[0]
    return {
        "n": n, "stage": stage, "T": _val(fp.temperature) - 273.15, "Rsys": _val(fs.water_recovery),
        "Qf": _prop(fp, "flow_vol_phase", "Liq"), "Qprod": _prop(fs.product.properties[0], "flow_vol_phase", "Liq"),
        "frep": _val(c.reverse_osmosis.factor_membrane_replacement), "herd": _val(c.energy_recovery_device.unit_cost),
        "hp": _val(c.high_pressure_pump.cost), "TIC": _val(c.TIC), "MLC": _val(c.maintenance_labor_chemical_factor),
        "W": _val(c.aggregate_flow_electricity) * 1000,
    }


def _oaro(fs) -> dict:
    """OARO per tahap (unit OARO + RO akhir), dipakai BOM pil 2 alur 2 (core.bom_desember)."""
    c = fs.costing
    n = int(_val(fs.NumberOfStages))
    stage = []
    for i in range(1, n + 1):
        akhir = i == n
        u, pp = (fs.RO if akhir else fs.OAROUnits[i]), fs.PrimaryPumps[i]
        if akhir:
            pin, pret = u.inlet, u.retentate
            Wp = _val(u.permeate.flow_mass_phase_comp[0, "Liq", "H2O"])
        else:
            pin, pret = u.feed_inlet, u.feed_outlet
            Wp = _val(u.permeate_outlet.flow_mass_phase_comp[0, "Liq", "H2O"])
        s = {
            "jenis": "RO" if akhir else "OARO",
            "r": _val(u.recovery_mass_phase_comp[0, "Liq", "H2O"]), "area": _val(u.area),
            "P": _val(pin.pressure[0]) / 1e5, "Pret": _val(pret.pressure[0]) / 1e5,
            "Wf": _val(pin.flow_mass_phase_comp[0, "Liq", "H2O"]), "Sf": _val(pin.flow_mass_phase_comp[0, "Liq", "NaCl"]),
            "Wp": Wp, "J": _val(u.flux_mass_phase_comp_avg[0, "Liq", "H2O"]),
            "pp_W": _val(pp.work_mechanical[0]), "pp_C": _val(pp.costing.capital_cost), "C_mem": _val(u.costing.capital_cost),
        }
        if not akhir:
            s["Psweep"] = _val(u.permeate_inlet.pressure[0]) / 1e5
        if i >= 2:
            rp = fs.RecyclePumps[i]
            s.update({"rp_W": _val(rp.work_mechanical[0]), "rp_C": _val(rp.costing.capital_cost)})
        e = fs.EnergyRecoveryDevices[i]
        s.update({"erd_W": _val(e.work_mechanical[0]), "erd_C": _val(e.costing.capital_cost)})
        stage.append(s)
    fp = fs.feed.properties[0]
    return {
        "n": n, "stage": stage, "T": _val(fp.temperature) - 273.15,
        "Qf": _prop(fp, "flow_vol_phase", "Liq"), "Qprod": _prop(fs.product.properties[0], "flow_vol_phase", "Liq"),
        "frep": _val(c.reverse_osmosis.factor_membrane_replacement), "TIC": _val(c.TIC),
        "hm": _val(c.reverse_osmosis.membrane_cost), "hm_hp": _val(c.reverse_osmosis.high_pressure_membrane_cost),
        "W": _val(c.aggregate_flow_electricity) * 1000,
    }


# ------------------------------------------------------------------- MVC
def _mvc(fs) -> dict:
    c, ev, cp = fs.costing, fs.evaporator, fs.compressor
    hd, hb = fs.hx_distillate, fs.hx_brine
    sp = fs.separator_feed.mixed_state[0]
    mf = _val(sp.flow_mass_phase_comp["Liq", "H2O"]) + _val(sp.flow_mass_phase_comp["Liq", "TDS"])
    R = _val(fs.recovery[0])
    md = _val(ev.properties_vapor[0].flow_mass_phase_comp["Vap", "H2O"])
    mb = mf - md
    tC = lambda b: _val(b.temperature) - 273.15  # noqa: E731

    def rho(m_kgs, pompa):
        """Densitas yang dipakai WaterTAP, dari W·η = (ṁ/ρ)·ΔP."""
        return m_kgs * _val(pompa.control_volume.deltaP[0]) / (_val(pompa.control_volume.work[0]) * _val(pompa.efficiency_pump[0]))

    q_hd = _val(hd.cold_side.heat[0])
    t_cd = tC(hd.cold_side.properties_out[0])
    t_f = tC(fs.feed.properties[0])
    return {
        "Tf": t_f, "Tb": tC(ev.properties_brine[0]), "Pev": _val(ev.properties_brine[0].pressure) / 1000,
        "PR": _val(cp.pressure_ratio), "eta": _val(cp.efficiency), "Uev": _val(ev.U), "Uhx": _val(hd.overall_heat_transfer_coefficient[0]),
        "Tcd": t_cd, "Tcb": tC(hb.cold_side.properties_out[0]), "Tdo": tC(hd.hot_side.properties_out[0]),
        "Tbo": tC(hb.hot_side.properties_out[0]),
        "cpf": q_hd / (R * mf * (t_cd - t_f)) / 1000,
        "dPf": _val(fs.pump_feed.control_volume.deltaP[0]) / 1000, "dPb": _val(fs.pump_brine.control_volume.deltaP[0]) / 1000,
        "dPd": _val(fs.pump_distillate.control_volume.deltaP[0]) / 1000, "ep": _val(fs.pump_feed.efficiency_pump[0]),
        "rf": rho(mf, fs.pump_feed), "rb": rho(mb, fs.pump_brine), "rd": rho(md, fs.pump_distillate),
        "rdp": _prop(fs.distillate.properties[0], "dens_mass_phase", "Liq", alt=992.0),
        "rmx": _prop(fs.mixer_feed.mixed_state[0], "dens_mass_phase", "Liq", alt=1057.0),
        "hev": _val(c.evaporator.unit_cost), "fmev": _val(c.evaporator.material_factor_cost),
        "hhx": _val(c.heat_exchanger.unit_cost), "fmhx": _val(c.heat_exchanger.material_factor_cost),
        "hcp": _val(c.compressor.unit_cost), "xcp": _val(c.compressor.exponent), "hmx": _val(c.mixer.unit_cost),
        "hp": _val(c.high_pressure_pump.unit_cost), "TIC": _val(c.TIC), "MLC": _val(c.maintenance_labor_chemical_factor),
        # pembanding
        "mf": mf, "wf": _val(sp.mass_frac_phase_comp["Liq", "TDS"]) if sp.is_property_constructed("mass_frac_phase_comp") else None,
        "R": R, "md": md, "mbw": _val(ev.properties_brine[0].flow_mass_phase_comp["Liq", "H2O"]),
        "Tin": tC(ev.properties_feed[0]), "dh": _prop(ev.properties_vapor[0], "dh_vap_mass"),
        "Qev": _val(ev.heat_transfer), "Pout": _val(cp.control_volume.properties_out[0].pressure) / 1000,
        "hin": _prop(cp.control_volume.properties_in[0], "enth_mass_phase", "Vap"),
        "hout": _prop(cp.control_volume.properties_out[0], "enth_mass_phase", "Vap"),
        "Wc": _val(cp.control_volume.work[0]), "Tout": _val(cp.control_volume.properties_out[0].temperature),
        "Tcond": _val(fs.condenser.control_volume.properties_out[0].temperature),
        "dT1": _val(ev.delta_temperature_in), "dT2": _val(ev.delta_temperature_out), "lmtd": _val(ev.lmtd),
        "Aev": _val(ev.area), "Qhd": q_hd, "lmtd_d": _val(hd.delta_temperature[0]), "Ahd": _val(hd.area),
        "Qhb": _val(hb.cold_side.heat[0]), "lmtd_b": _val(hb.delta_temperature[0]), "Ahb": _val(hb.area),
        "Wpf": _val(fs.pump_feed.control_volume.work[0]), "Wpb": _val(fs.pump_brine.control_volume.work[0]),
        "Wpd": _val(fs.pump_distillate.control_volume.work[0]),
        "Qd": _prop(fs.distillate.properties[0], "flow_vol_phase", "Liq"),
        "C_ev": _val(ev.costing.capital_cost), "C_hd": _val(hd.costing.capital_cost), "C_hb": _val(hb.costing.capital_cost),
        "C_cp": _val(cp.costing.capital_cost), "C_mx": _val(fs.mixer_feed.costing.capital_cost),
        "C_pp": sum(_val(getattr(fs, p).costing.capital_cost) for p in ("pump_feed", "pump_brine", "pump_distillate")),
    }


# ------------------------------------------------------------------- kristalisator
def _kristal(fs) -> dict:
    kr, c = fs.crystallizer, fs.costing
    pin, pout, ps, pv = kr.properties_in[0], kr.properties_out[0], kr.properties_solids[0], kr.properties_vapor[0]
    cc = c.crystallizer
    return {
        "Y": _val(kr.crystallization_yield["NaCl"]), "Top": _val(kr.temperature_operating) - 273.15,
        "Tin": _val(pin.temperature) - 273.15, "Pop": _val(kr.pressure_operating) / 1000,
        "rL": _prop(pout, "dens_mass_phase", "Liq"), "rs": _prop(pout, "dens_mass_solute", "Sol", alt=2115.0),
        "cpL": (_prop(pout, "cp_mass_phase", "Liq") or 0) / 1000, "cps": (_prop(pout, "cp_mass_solute", "Sol") or 0) / 1000,
        "dHc": _prop(ps, "dh_crystallization_mass_comp", "NaCl", alt=-520e3) / 1000,
        "hf": _prop(pin, "enth_mass_phase", "Liq") / 1000, "hL": _prop(pout, "enth_mass_phase", "Liq") / 1000,
        "hs": _prop(pout, "enth_mass_solute", "Sol") / 1000,
        "L": _val(kr.crystal_median_length) * 1000, "G": _val(kr.crystal_growth_rate), "KSB": _val(kr.souders_brown_constant),
        "dTa": _val(kr.approach_temperature_heat_exchanger), "head": _val(cc.pump_head_height), "ep": _val(cc.efficiency_pump),
        "Pst": _val(cc.steam_pressure), "hst": _val(c.steam_cost) if hasattr(c, "steam_cost") else _val(c.steam),
        "fob": _val(cc.fob_unit_cost), "ref": _val(cc.ref_capacity), "exp": _val(cc.ref_exponent), "iec": _val(cc.iec_percent),
        "TIC": _val(c.TIC), "MLC": _val(c.maintenance_labor_chemical_factor),
        # pembanding
        "cr": _val(kr.solids.flow_mass_phase_comp[0, "Sol", "NaCl"]),
        "MLs": _val(pout.flow_mass_phase_comp["Liq", "NaCl"]), "MLw": _val(pout.flow_mass_phase_comp["Liq", "H2O"]),
        "wsat": _prop(pout, "solubility_mass_frac_phase_comp", "Liq", "NaCl"),
        "mv": _val(pv.flow_mass_phase_comp["Vap", "H2O"]), "dh": _prop(pout, "dh_vap_mass_solvent"),
        "hv": _prop(pout, "enth_mass_solvent", "Vap"), "Q": _val(kr.work_mechanical[0]),
        "ssat": _val(kr.relative_supersaturation["NaCl"]), "tres": _val(kr.t_res),
        "phi": _val(kr.product_volumetric_solids_fraction), "V": _val(kr.volume_suspension),
        "rmag": _val(kr.dens_mass_magma), "rsl": _val(kr.dens_mass_slurry),
        "rv": _prop(pout, "dens_mass_solvent", "Vap"), "D": _val(kr.diameter_crystallizer), "hsl": _val(kr.height_slurry),
        "H": _val(kr.height_crystallizer), "Qcirc": _val(kr.magma_circulation_flow_vol),
        "steam": _val(c.aggregate_flow_steam) if hasattr(c, "aggregate_flow_steam") else None,
        "W": _val(c.aggregate_flow_electricity) * 1000, "C": _val(kr.costing.capital_cost),
    }
