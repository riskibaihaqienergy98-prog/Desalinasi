"""Crystallizer NaCl WaterTAP sebagai FlowsheetInterface (WaterTAP tidak menyediakan `_ui.py`).

Dibangun mengikuti `watertap.flowsheets.crystallization.sim_simple_crystallizer` (kasus yield
di-fix). Definisi input/output dibuat dengan format yang sama seperti file `_ui.py` WaterTAP.
"""
from __future__ import annotations

import contextlib
import io


def bangun(build_options=None, **kwargs):
    import idaes.core.util.scaling as iscale
    import idaes.logger as idaeslog
    from idaes.core import FlowsheetBlock, UnitModelCostingBlock
    from pyomo.environ import ConcreteModel
    from watertap.core.solvers import get_solver
    from watertap.costing import CrystallizerCostType, WaterTAPCosting
    from watertap.property_models.unit_specific import cryst_prop_pack as props
    from watertap.unit_models.crystallizer import Crystallization

    m = ConcreteModel()
    m.fs = FlowsheetBlock(dynamic=False)
    m.fs.properties = props.NaClParameterBlock()
    m.fs.crystallizer = c = Crystallization(property_package=m.fs.properties)
    c.inlet.flow_mass_phase_comp[0, "Liq", "NaCl"].fix(10.5119)
    c.inlet.flow_mass_phase_comp[0, "Liq", "H2O"].fix(38.9326)
    c.inlet.flow_mass_phase_comp[0, "Sol", "NaCl"].fix(1e-6)
    c.inlet.flow_mass_phase_comp[0, "Vap", "H2O"].fix(1e-6)
    c.inlet.pressure[0].fix(101325)
    c.inlet.temperature[0].fix(273.15 + 25)
    c.temperature_operating.fix(273.15 + 55)
    c.crystallization_yield["NaCl"].fix(0.7)
    c.crystal_growth_rate.fix()
    c.souders_brown_constant.fix()
    c.crystal_median_length.fix()
    for indeks, sf in ((("Liq", "H2O"), 1e-1), (("Liq", "NaCl"), 1e-1), (("Vap", "H2O"), 1e0), (("Sol", "NaCl"), 1e-1)):
        m.fs.properties.set_default_scaling("flow_mass_phase_comp", sf, index=indeks)
    iscale.calculate_scaling_factors(m.fs)
    m.fs.costing = WaterTAPCosting()
    c.costing = UnitModelCostingBlock(flowsheet_costing_block=m.fs.costing,
                                      costing_method_arguments={"cost_type": CrystallizerCostType.mass_basis})
    m.fs.costing.cost_process()
    m.fs.costing.initialize()
    with contextlib.redirect_stdout(io.StringIO()):
        c.initialize(outlvl=idaeslog.ERROR)
        get_solver().solve(m)
    return m


def selesaikan(flowsheet=None):
    from watertap.core.solvers import get_solver

    return get_solver().solve(flowsheet)


def ekspor(flowsheet=None, exports=None, build_options=None, **kwargs):
    from pyomo.environ import units as u

    fs = flowsheet
    c = fs.crystallizer
    kg_s = u.kg / u.s
    masuk = [
        (c.inlet.flow_mass_phase_comp[0, "Liq", "H2O"], "Crystallizer feed water mass flowrate", kg_s, "kg/s", 3,
         "Inlet water mass flowrate to the crystallizer", "Feed"),
        (c.inlet.flow_mass_phase_comp[0, "Liq", "NaCl"], "Crystallizer feed NaCl mass flowrate", kg_s, "kg/s", 3,
         "Inlet dissolved NaCl mass flowrate to the crystallizer", "Feed"),
        (c.temperature_operating, "Crystallizer operating temperature", u.K, "K", 1,
         "Operating temperature of the crystallizer", "Crystallizer"),
        (c.crystallization_yield["NaCl"], "Crystallization yield", u.dimensionless, "fraction", 3,
         "Fraction of inlet NaCl that crystallizes", "Crystallizer"),
        (c.crystal_growth_rate, "Crystal growth rate", u.m / u.s, "m/s", 10, "Crystal growth rate", "Crystallizer"),
        (c.crystal_median_length, "Crystal median length", u.mm, "mm", 3, "Median length of the crystals", "Crystallizer"),
        (c.souders_brown_constant, "Souders-Brown constant", u.m / u.s, "m/s", 4,
         "Souders-Brown constant for vapor disengagement", "Crystallizer"),
        (fs.costing.utilization_factor, "Utilization factor", u.dimensionless, "fraction", 2,
         "Utilization factor - [annual use hours/total hours in year]", "System costing"),
        (fs.costing.electricity_cost, "Electricity cost", fs.costing.base_currency / u.kWh, "$/kWh", 3,
         "Electricity cost", "System costing"),
        (fs.costing.steam_cost, "Steam cost", fs.costing.base_currency / u.kg, "$/kg", 4,
         "Cost of steam used for crystallizer heating", "System costing"),
    ]
    for obj, nama, ui, tampil, bulat, ket, kat in masuk:
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=True, input_category=kat, is_output=False)
    keluar = [
        (c.solids.flow_mass_phase_comp[0, "Sol", "NaCl"], "NaCl crystal production", u.tonne / u.hr, "t/h", 3,
         "Mass flowrate of NaCl crystals", "Products"),
        (c.vapor.flow_mass_phase_comp[0, "Vap", "H2O"], "Evaporated water (condensate)", u.kg / u.hr,
         "kg/h", 1, "Water evaporated in the crystallizer", "Products"),
        (c.outlet.flow_mass_phase_comp[0, "Liq", "H2O"], "Mother liquor water flowrate", kg_s, "kg/s", 3,
         "Water leaving with the mother liquor (bittern)", "Products"),
        (c.outlet.flow_mass_phase_comp[0, "Liq", "NaCl"], "Mother liquor NaCl flowrate", kg_s, "kg/s", 3,
         "Dissolved NaCl leaving with the mother liquor (bittern)", "Products"),
        (c.work_mechanical[0], "Crystallizer heat requirement", u.kW, "kW", 1,
         "Thermal energy required by the crystallizer", "Crystallizer design"),
        (c.diameter_crystallizer, "Crystallizer diameter", u.m, "m", 2, "Crystallizer diameter", "Crystallizer design"),
        (c.height_crystallizer, "Crystallizer height", u.m, "m", 2, "Crystallizer height", "Crystallizer design"),
        (c.volume_suspension, "Suspension volume", u.m**3, "m3", 2, "Volume of the crystal suspension", "Crystallizer design"),
        (c.t_res, "Residence time", u.hr, "hr", 3, "Crystal residence time", "Crystallizer design"),
        (c.dens_mass_magma, "Magma density", u.kg / u.m**3, "kg/m3", 1, "Mass of crystals per volume of magma",
         "Crystallizer design"),
        (fs.costing.total_capital_cost, "Total capital cost", fs.costing.base_currency, "$", 0, "Total capital cost",
         "Cost metrics"),
        (fs.costing.total_operating_cost, "Total operating cost", fs.costing.base_currency / u.year, "$/year", 0,
         "Total operating cost including steam", "Cost metrics"),
    ]
    for obj, nama, ui, tampil, bulat, ket, kat in keluar:
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=False, is_output=True, output_category=kat)


def buat_interface():
    from idaes_flowsheet_processor.api import FlowsheetInterface

    return FlowsheetInterface(name="Crystallizer NaCl", do_export=ekspor, do_build=bangun, do_solve=selesaikan,
                              build_options={})


# Agar bisa dipakai di Mode Model Tunggal seperti modul `_ui.py` WaterTAP.
export_to_ui = buat_interface
