"""Membrane distillation (MD) WaterTAP sebagai FlowsheetInterface (WaterTAP tidak menyediakan `_ui.py`).

Memakai `watertap.flowsheets.MD.MD_single_stage_continuous_recirculation` dalam mode simulasi
(recovery dan luas membran di-fix). Pemanas pada flowsheet ini adalah pemanas LISTRIK tanpa
pemulihan panas, sehingga konsumsi energinya sangat tinggi; hasilnya berguna sebagai pembanding.
"""
from __future__ import annotations

import contextlib
import io


def _d(o):
    """Objek data skalar dari komponen (ambil indeks waktu 0 bila terindeks)."""
    if not o.is_indexed():
        return o
    return o[0] if 0 in o.index_set() else next(iter(o.values()))


def bangun(build_options=None, **kwargs):
    from watertap.core.solvers import get_solver
    from watertap.flowsheets.MD import MD_single_stage_continuous_recirculation as md

    solver = get_solver()
    with contextlib.redirect_stdout(io.StringIO()):
        m = md.build()
        md.set_operating_conditions(m)
        md.initialize_system(m, solver=solver)
        solver.solve(m)
    m.fs.reject.properties[0].mass_frac_phase_comp["Liq", "TDS"]
    m.fs.permeate.properties[0].flow_vol_phase["Liq"]
    return m


def selesaikan(flowsheet=None):
    from watertap.core.solvers import get_solver

    return get_solver().solve(flowsheet)


def ekspor(flowsheet=None, exports=None, build_options=None, **kwargs):
    from pyomo.environ import units as u

    fs = flowsheet
    md = fs.MD
    kg_s = u.kg / u.s
    masuk = [
        (fs.feed.properties[0].flow_mass_phase_comp["Liq", "H2O"], "Feed water mass flowrate", kg_s, "kg/s", 3,
         "Inlet water mass flowrate", "Feed"),
        (fs.feed.properties[0].flow_mass_phase_comp["Liq", "TDS"], "Feed TDS mass flowrate", kg_s, "kg/s", 4,
         "Inlet TDS mass flowrate", "Feed"),
        (fs.overall_recovery, "MD overall water recovery", u.dimensionless, "fraction", 3,
         "Overall process water recovery", "Membrane distillation"),
        (md.area, "MD membrane area", u.m**2, "m2", 1, "MD membrane area", "Membrane distillation"),
        (md.length, "MD module length", u.m, "m", 2, "Length of the MD module", "Membrane distillation"),
        (_d(md.permeability_coef), "MD membrane permeability coefficient", u.kg / u.m / u.s / u.Pa, "kg/m-s-Pa", 13,
         "Membrane permeability coefficient", "Membrane distillation"),
        (md.membrane_thickness, "MD membrane thickness", u.mm, "mm", 3, "Membrane thickness", "Membrane distillation"),
        (md.membrane_thermal_conductivity, "MD membrane thermal conductivity", u.W / u.K / u.m, "W/K-m", 3,
         "Membrane thermal conductivity", "Membrane distillation"),
        (md.hot_ch.channel_height, "MD hot channel height", u.mm, "mm", 2, "Hot channel height", "Membrane distillation"),
        (md.hot_ch.spacer_porosity, "MD hot channel spacer porosity", u.dimensionless, "fraction", 2,
         "Hot channel spacer porosity", "Membrane distillation"),
        (fs.heater.control_volume.properties_out[0].temperature, "Heater outlet temperature", u.K, "K", 1,
         "Feed temperature entering the MD hot channel", "Heater and chiller"),
        (fs.chiller.control_volume.properties_out[0].temperature, "Chiller outlet temperature", u.K, "K", 1,
         "Permeate temperature entering the MD cold channel", "Heater and chiller"),
        (_d(fs.hx.overall_heat_transfer_coefficient), "Heat exchanger heat transfer coefficient", u.W / u.K / u.m**2,
         "W/K-m2", 0, "Overall heat transfer coefficient of the heat exchanger", "Heater and chiller"),
        (fs.hx.area, "Heat exchanger area", u.m**2, "m2", 1, "Heat exchanger area", "Heater and chiller"),
        (_d(fs.pump_feed.efficiency_pump), "Feed pump efficiency", u.dimensionless, "fraction", 2,
         "Efficiency of feed pump", "Pumps"),
        (fs.costing.utilization_factor, "Utilization factor", u.dimensionless, "fraction", 2,
         "Utilization factor - [annual use hours/total hours in year]", "System costing"),
        (fs.costing.electricity_cost, "Electricity cost", fs.costing.base_currency / u.kWh, "$/kWh", 3,
         "Electricity cost", "System costing"),
    ]
    for obj, nama, ui, tampil, bulat, ket, kat in masuk:
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=True, input_category=kat, is_output=False)
    keluar = [
        (fs.permeate.properties[0].flow_vol_phase["Liq"], "Permeate volumetric flow rate", u.m**3 / u.hr, "m3/h", 3,
         "Product water volumetric flow rate", "System metrics"),
        (fs.reject.properties[0].mass_frac_phase_comp["Liq", "TDS"], "Reject TDS mass fraction", u.dimensionless,
         "fraction", 4, "TDS mass fraction of the reject brine", "System metrics"),
        (_d(fs.heater.control_volume.heat), "Heater duty", u.kW, "kW", 1, "Electric heater duty", "Heater and chiller"),
        (_d(fs.chiller.control_volume.heat), "Chiller duty", u.kW, "kW", 1, "Chiller duty (negative = heat removed)",
         "Heater and chiller"),
        (fs.costing.specific_energy_consumption, "Specific energy consumption", u.kWh / u.m**3, "kWh/m3", 1,
         "Specific energy consumption per m3 of permeate", "Cost metrics"),
        (fs.costing.LCOW, "Levelized cost of water", fs.costing.base_currency / u.m**3, "$/m3", 3,
         "Levelized cost of water", "Cost metrics"),
        (fs.costing.total_capital_cost, "Total capital cost", fs.costing.base_currency, "$", 0, "Total capital cost",
         "Cost metrics"),
        (fs.costing.total_operating_cost, "Total operating cost", fs.costing.base_currency / u.year, "$/year", 0,
         "Total operating cost", "Cost metrics"),
    ]
    for obj, nama, ui, tampil, bulat, ket, kat in keluar:
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=False, is_output=True, output_category=kat)


def buat_interface():
    from idaes_flowsheet_processor.api import FlowsheetInterface

    return FlowsheetInterface(name="Membrane distillation", do_export=ekspor, do_build=bangun, do_solve=selesaikan,
                              build_options={})


# Agar bisa dipakai di Mode Model Tunggal seperti modul `_ui.py` WaterTAP.
export_to_ui = buat_interface
