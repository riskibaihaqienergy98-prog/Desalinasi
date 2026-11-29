"""Pretreatment air laut dengan unit zero-order (ZO) WaterTAP sebagai FlowsheetInterface.

WaterTAP 1.8.0 menyediakan unitnya di `watertap.unit_models.zero_order` (data teknis & biaya di
`watertap/data/techno_economic/*.yaml`) tetapi tidak menyediakan `_ui.py`. Flowsheet di sini
dirakit seperti blok pretreatment `watertap.flowsheets.seawater_RO_desalination`:

    umpan -> unit ZO (berurutan) -> air terolah            (+ limbah/lumpur dari unit pemisah)

* Paket properti ZO (`WaterParameterBlock`, komponen H2O + tds + tss), biaya `ZeroOrderCosting`
  dengan definisi studi kasus Seawater RO Desalination (USD 2018).
* Unit pemisah (clarifier, UF, cartridge) membuang sebagian air sebagai lumpur/backwash. TDS
  ikut terbagi sebanding air (fraksi TDS terbuang = 1 − recovery air) sehingga konsentrasi garam
  tidak berubah — garam terlarut memang lolos pada unit-unit ini.
* Model ZO linear terhadap debit, tetapi biayanya mengikuti hukum pangkat debit (skala ekonomi),
  sehingga di Mode Rantai disolve langsung pada debit per train (tanpa faktor skala).
"""
from __future__ import annotations

import contextlib
import io
import os
from functools import partial

# id model -> daftar (nama blok, kelas unit ZO, subtipe proses, label tampilan)
UNIT_ZO: dict[str, list[tuple[str, str, str | None, str]]] = {
    "KOAG_ZO": [("koagulasi", "CoagulationFlocculationZO", None, "Coagulation-flocculation")],
    "CLARIFIER_ZO": [("clarifier", "ClarifierZO", None, "Clarifier")],
    "UF_ZO": [("uf", "UltraFiltrationZO", None, "Ultrafiltration")],
    "ANTISKALAN_ZO": [("antiskalan", "ChemicalAdditionZO", "anti-scalant", "Antiscalant addition"),
                      ("cartridge", "CartridgeFiltrationZO", None, "Cartridge filter")],
}
NAMA_ZO = {
    "KOAG_ZO": "Koagulasi-flokulasi (zero-order)",
    "CLARIFIER_ZO": "Clarifier (zero-order)",
    "UF_ZO": "Ultrafiltrasi UF (zero-order)",
    "ANTISKALAN_ZO": "Antiscalant + cartridge filter (zero-order)",
}

# Umpan acuan saat build: 500 m³/jam air laut 35 g/L, TSS 20 mg/L.
_ACUAN_KG_S = {"H2O": 494_000 / 3600, "tds": 17_500 / 3600, "tss": 10 / 3600}
_DENSITAS_ACUAN = 1023.0


def file_biaya() -> str:
    import watertap

    return os.path.join(os.path.dirname(watertap.__file__), "flowsheets", "seawater_RO_desalination",
                        "seawater_RO_desalination_global_costing.yaml")


def unit_dalam(fs):
    """Blok unit ZO dalam flowsheet, berurutan."""
    return [fs.component(nama) for nama, *_ in UNIT_ZO[fs.model_zo]]


def setel_densitas(m, rho: float) -> None:
    """Densitas larutan (kg/m³) untuk konversi massa → debit volume di semua blok properti ZO."""
    from pyomo.environ import Param

    for p in m.component_data_objects(Param, descend_into=True):
        if p.parent_component().local_name == "dens_mass":
            p.set_value(rho)


def bangun(model_id: str, build_options=None, **kwargs):
    import idaes.logger as idaeslog
    import pyomo.environ as pyo
    import watertap.unit_models.zero_order as zo
    from idaes.core import FlowsheetBlock, UnitModelCostingBlock
    from idaes.core.util.initialization import propagate_state
    from idaes.models.unit_models import Feed, Product
    from pyomo.network import Arc
    from watertap.core.solvers import get_solver
    from watertap.core.wt_database import Database
    from watertap.core.zero_order_properties import WaterParameterBlock
    from watertap.costing.zero_order_costing import ZeroOrderCosting

    m = pyo.ConcreteModel()
    m.db = Database()
    m.fs = FlowsheetBlock(dynamic=False)
    m.fs.model_zo = model_id
    m.fs.properties = WaterParameterBlock(solute_list=["tds", "tss"])
    m.fs.feed = Feed(property_package=m.fs.properties)
    unit = []
    for nama, kelas, sub, _ in UNIT_ZO[model_id]:
        kw = {"property_package": m.fs.properties, "database": m.db}
        if sub:
            kw["process_subtype"] = sub
        u = getattr(zo, kelas)(**kw)
        m.fs.add_component(nama, u)
        u.load_parameters_from_database(use_default_removal=True)
        unit.append(u)
    m.fs.produk = Product(property_package=m.fs.properties)

    arus, sebelum = [], m.fs.feed.outlet
    for i, u in enumerate(unit):
        arus.append(Arc(source=sebelum, destination=u.inlet))
        m.fs.add_component(f"arus_{i}", arus[-1])
        sebelum = u.treated if hasattr(u, "treated") else u.outlet
    m.fs.arus_produk = Arc(source=sebelum, destination=m.fs.produk.inlet)
    pemisah = [u for u in unit if hasattr(u, "byproduct")]
    if pemisah:
        # Paling banyak satu unit pemisah per model (cukup untuk semua model di UNIT_ZO).
        u = pemisah[-1]
        m.fs.limbah = Product(property_package=m.fs.properties)
        m.fs.arus_limbah = Arc(source=u.byproduct, destination=m.fs.limbah.inlet)
        # TDS terbagi sebanding air: konsentrasi garam air terolah = umpan.
        u.removal_frac_mass_comp[0, "tds"].unfix()
        u.tds_ikut_air = pyo.Constraint(
            expr=u.removal_frac_mass_comp[0, "tds"] == 1 - u.recovery_frac_mass_H2O[0])
    pyo.TransformationFactory("network.expand_arcs").apply_to(m)

    for j, v in _ACUAN_KG_S.items():
        m.fs.feed.flow_mass_comp[0, j].fix(v)
    setel_densitas(m, _DENSITAS_ACUAN)

    m.fs.costing = ZeroOrderCosting(case_study_definition=file_biaya())
    for u in unit:
        u.costing = UnitModelCostingBlock(flowsheet_costing_block=m.fs.costing)
    m.fs.costing.cost_process()
    m.fs.costing.add_LCOW(m.fs.produk.properties[0].flow_vol)
    m.fs.costing.add_specific_energy_consumption(m.fs.produk.properties[0].flow_vol)
    setel_densitas(m, _DENSITAS_ACUAN)          # blok properti yang dibuat costing

    with contextlib.redirect_stdout(io.StringIO()):
        m.fs.feed.initialize(outlvl=idaeslog.CRITICAL)
        for a, u in zip(arus, unit):
            propagate_state(a)
            u.initialize(outlvl=idaeslog.CRITICAL)
        propagate_state(m.fs.arus_produk)
        if pemisah:
            propagate_state(m.fs.arus_limbah)
        m.fs.costing.initialize()
        hasil = get_solver().solve(m)
    if not pyo.check_optimal_termination(hasil):
        raise RuntimeError(f"Model zero-order {model_id} tidak konvergen pada kondisi acuan.")
    return m


def selesaikan(flowsheet=None):
    from watertap.core.solvers import get_solver

    return get_solver().solve(flowsheet)


def ekspor(model_id: str, flowsheet=None, exports=None, build_options=None, **kwargs):
    from pyomo.environ import units as u

    fs = flowsheet
    kg_s, mg_L, kwh_m3 = u.kg / u.s, u.mg / u.L, u.kWh / u.m**3
    usd = fs.costing.base_currency

    def masuk(obj, nama, ui, tampil, bulat, ket, kat):
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=True, input_category=kat, is_output=False)

    def keluar(obj, nama, ui, tampil, bulat, ket, kat):
        exports.add(obj=obj, name=nama, ui_units=ui, display_units=tampil, rounding=bulat, description=ket,
                    is_input=False, is_output=True, output_category=kat)

    f = fs.feed
    masuk(f.flow_mass_comp[0, "H2O"], "Feed water mass flowrate", kg_s, "kg/s", 3, "Inlet water mass flowrate", "Feed")
    masuk(f.flow_mass_comp[0, "tds"], "Feed TDS mass flowrate", kg_s, "kg/s", 4,
          "Inlet total dissolved solids mass flowrate", "Feed")
    masuk(f.flow_mass_comp[0, "tss"], "Feed TSS mass flowrate", kg_s, "kg/s", 6,
          "Inlet total suspended solids mass flowrate", "Feed")

    for (nama, kelas, _, label), b in zip(UNIT_ZO[model_id], unit_dalam(fs)):
        if kelas == "CoagulationFlocculationZO":
            masuk(b.alum_dose, "Alum dose", mg_L, "mg/L", 2, "Aluminium sulphate dose", label)
            masuk(b.polymer_dose, "Polymer dose", mg_L, "mg/L", 3, "Polymer flocculant aid dose", label)
            masuk(b.rapid_mix_retention_time, "Rapid mix retention time", u.s, "s", 1,
                  "Hydraulic retention time of the rapid mix basin", label)
            masuk(b.floc_retention_time, "Flocculation retention time", u.min, "min", 1,
                  "Hydraulic retention time of the flocculation basins", label)
            masuk(b.velocity_gradient_rapid_mix, "Rapid mix velocity gradient", u.s**-1, "1/s", 0,
                  "Velocity gradient G of the rapid mixer", label)
            masuk(b.velocity_gradient_floc, "Flocculation velocity gradient", u.s**-1, "1/s", 0,
                  "Velocity gradient G of the flocculators", label)
        elif kelas == "ChemicalAdditionZO":
            masuk(b.chemical_dosage, "Antiscalant dose", mg_L, "mg/L", 2, "Antiscalant dose in the feed water", label)
            masuk(b.ratio_in_solution, "Antiscalant solution strength", u.dimensionless, "fraction", 2,
                  "Mass fraction of active chemical in the dosing solution", label)
        else:
            masuk(b.recovery_frac_mass_H2O[0], f"{label} water recovery", u.dimensionless, "fraction", 4,
                  "Fraction of inlet water leaving in the treated stream", label)
            masuk(b.removal_frac_mass_comp[0, "tss"], f"{label} TSS removal", u.dimensionless, "fraction", 4,
                  "Fraction of inlet suspended solids sent to the waste stream", label)
            masuk(b.energy_electric_flow_vol_inlet, f"{label} electricity intensity", kwh_m3, "kWh/m3", 5,
                  "Electricity use per volume of feed", label)

    c = fs.costing
    masuk(c.electricity_cost, "Electricity cost", c.base_currency / u.kWh, "$/kWh", 4,
          "Electricity cost (zero-order case study)", "System costing")
    kelas_ada = {kls for _, kls, _, _ in UNIT_ZO[model_id]}
    bahan = []
    if "CoagulationFlocculationZO" in kelas_ada:
        bahan += [("alum_cost", "Alum cost"), ("polymer_cost", "Polymer cost")]
    if "ChemicalAdditionZO" in kelas_ada:
        bahan.append(("anti-scalant_cost", "Antiscalant cost"))
    for komp, nama in bahan:
        masuk(c.component(komp), nama, usd / u.kg, "$/kg", 3, f"{nama} per kg of commercial product", "System costing")

    p = fs.produk.properties[0]
    keluar(p.flow_vol, "Treated water flowrate", u.m**3 / u.hr, "m3/h", 2, "Volumetric flowrate of treated water",
           "Products")
    keluar(p.conc_mass_comp["tds"], "Treated water TDS concentration", mg_L, "mg/L", 0,
           "TDS concentration of treated water", "Products")
    keluar(p.conc_mass_comp["tss"], "Treated water TSS concentration", mg_L, "mg/L", 4,
           "TSS concentration of treated water", "Products")
    if hasattr(fs, "limbah"):
        w = fs.limbah.properties[0]
        keluar(w.flow_vol, "Waste (sludge/backwash) flowrate", u.m**3 / u.hr, "m3/h", 2,
               "Volumetric flowrate of the waste stream", "Products")
        keluar(w.flow_mass_comp["tss"], "Suspended solids to waste", u.kg / u.hr, "kg/h", 3,
               "Suspended solids removed to the waste stream", "Products")
    for (nama, kelas, _, label), b in zip(UNIT_ZO[model_id], unit_dalam(fs)):
        keluar(b.electricity[0], f"{label} power", u.kW, "kW", 3, f"Electricity demand of the {label.lower()}",
               "Unit design")
        if kelas == "CoagulationFlocculationZO":
            keluar(b.rapid_mix_basin_vol, "Rapid mix basin volume", u.m**3, "m3", 2, "Rapid mix basin volume",
                   "Unit design")
            keluar(b.floc_basin_vol, "Flocculation basin volume", u.m**3, "m3", 1, "Flocculation basin volume",
                   "Unit design")
            keluar(b.alum_flow_mass, "Alum consumption", u.kg / u.hr, "kg/h", 2, "Alum consumption", "Unit design")
            keluar(b.polymer_flow_mass, "Polymer consumption", u.kg / u.hr, "kg/h", 3, "Polymer consumption",
                   "Unit design")
        elif kelas == "ChemicalAdditionZO":
            keluar(b.chemical_flow_vol[0], "Antiscalant solution flowrate", u.L / u.hr, "L/h", 3,
                   "Volumetric flowrate of antiscalant dosing solution", "Unit design")
        keluar(b.costing.capital_cost, f"{label} capital cost", usd, "$", 0, f"Capital cost of the {label.lower()}",
               "Cost metrics")
    keluar(c.total_capital_cost, "Total capital cost", usd, "$", 0, "Total capital cost", "Cost metrics")
    keluar(c.total_operating_cost, "Total operating cost", usd / u.year, "$/year", 0,
           "Total operating cost including chemicals", "Cost metrics")
    keluar(c.LCOW, "Levelized cost of water", usd / u.m**3, "$/m3", 4, "Levelized cost of treated water",
           "Cost metrics")
    keluar(c.specific_energy_consumption, "Specific energy consumption", u.kWh / u.m**3, "kWh/m3", 5,
           "Electricity per volume of treated water", "Cost metrics")


def buat_interface(model_id: str):
    from idaes_flowsheet_processor.api import FlowsheetInterface

    return FlowsheetInterface(name=NAMA_ZO[model_id], do_export=partial(ekspor, model_id),
                              do_build=partial(bangun, model_id), do_solve=selesaikan, build_options={})
