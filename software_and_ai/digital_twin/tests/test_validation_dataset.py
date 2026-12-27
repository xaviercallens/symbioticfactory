"""
Symbiotic Factory — validation dataset tests
============================================
License: GNU GPLv3

The dataset file is the contract: it lists the points this twin is waiting
for, it is empty until they are measured, and every correlation that depends
on a missing point must report itself uncalibrated rather than returning a
number as if it were validated.

These tests check the contract holds in BOTH directions:

  * the file exists, names every point with its units and method, and is
    still marked empty;
  * each module that waits on a point exposes is_calibrated() == False and
    says NOT CALIBRATED in its own report;
  * filling a row is not the same as relaxing a gate.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]
DATASET = TWIN_DIR / "VALIDATION_DATASET.md"


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def dataset_text():
    return DATASET.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# The file itself
# ---------------------------------------------------------------------------
def test_the_dataset_exists(dataset_text):
    assert DATASET.is_file()
    assert dataset_text.strip()


def test_it_is_still_empty_and_says_so(dataset_text):
    """When this fails because a row was filled, fill in the module too.

    Thirteen rows, not six, and all still empty. Five cover the nutrient
    loop, of which the phosphorus partition decides whether the published
    88.6% closure can stand. Two cover organic and inorganic carbon, added
    when it emerged that the twin reports H:C against TOTAL carbon while
    every permanence framework specifies H:Corg. Every one was added because
    a measurement was found to be missing, never because one was taken.
    """
    assert "**Status: EMPTY.**" in dataset_text
    assert dataset_text.count("*(empty)*") == 13


def test_the_nutrient_rows_name_what_no_measurement_can_rescue(dataset_text):
    """The nitrogen ceiling is stoichiometric, so the file says so.

    Someone reading a list of pending measurements could reasonably assume
    every gap is one measurement away from closing. One of them is not.
    """
    assert "No measurement can rescue the nitrogen claim" in dataset_text
    assert "6.25%" in dataset_text
    assert "95.5%" in dataset_text


def test_the_organic_carbon_rows_say_which_way_the_error_runs(dataset_text):
    """Corg <= Ctotal, so H:Corg >= H:C: the twin's ratio is OPTIMISTIC.

    A reader who got this sign backwards would think the twin was being
    cautious when it was doing the opposite, so the file states it.
    """
    assert "H:Corg >= H:C" in dataset_text
    assert "understates" in dataset_text
    assert "optimistic" in dataset_text


def test_filling_those_rows_cannot_pass_the_co2_gate_by_itself(dataset_text):
    assert "cannot make the net CO2 gate pass on its own" in dataset_text


#: The five measurement families the twin is waiting for, with the unit each
#: must be reported in and a word from its method.
REQUIRED_POINTS = [
    ("kLa", "1/h", "gassing-out"),
    ("Photon flux density at the reactor **wall**", "mol", "Quantum sensor"),
    ("Photon flux density at the reactor **centre**", "mol", "Quantum sensor"),
    ("Trichome length distribution", "m", "micrographs"),
    ("Dry weight", "L", "105"),
    ("CO", "kg", "Gravimetric"),
]


@pytest.mark.parametrize("quantity,unit,method", REQUIRED_POINTS)
def test_every_required_point_has_units_and_a_method(dataset_text, quantity,
                                                     unit, method):
    assert quantity in dataset_text, f"{quantity} is not listed"
    assert method in dataset_text, f"{quantity} has no method ({method})"
    assert unit in dataset_text


def test_each_point_names_the_module_that_waits_on_it(dataset_text):
    for module in ("kla_correlation.py", "energy_carbon.py",
                   "hydrodynamic_stress.py", "chlorella_flux.py",
                   "idaes_master_flowsheet.py"):
        assert module in dataset_text, f"{module} is not referenced"


def test_it_says_filling_a_row_is_not_relaxing_a_gate(dataset_text):
    """The one confusion that would undo the whole point of the gates."""
    assert "does **not** mean relaxing" in dataset_text
    assert "gates are measurements of the design, not of this file" in \
        dataset_text


def test_the_dry_weight_row_does_not_claim_calibration_from_being_in_band(
        dataset_text):
    assert "being\nin band is not being calibrated" in dataset_text


# ---------------------------------------------------------------------------
# The modules report themselves uncalibrated
# ---------------------------------------------------------------------------
def test_kla_is_uncalibrated_and_says_so():
    kla = _load("02_WATER_Simulations/kla_correlation.py", "sf_kla_vd")
    assert kla.is_calibrated() is False
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        kla.run_simulation()
    assert "NOT CALIBRATED" in buffer.getvalue()


def test_shear_is_undecidable_and_says_so():
    shear = _load("02_WATER_Simulations/hydrodynamic_stress.py", "sf_sh_vd")
    assert shear.is_decidable() is False
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        shear.run_simulation()
    assert "NOT DECIDABLE" in buffer.getvalue()


def test_growth_reports_in_band_is_not_calibrated():
    chlorella = _load("05_WETWARE_Simulations/chlorella_flux.py", "sf_ch_vd")
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        chlorella.run_simulation()
    out = buffer.getvalue()
    assert "NOT calibrated" in out
    assert "VALIDATION_DATASET.md" in out


def test_the_flowsheet_passes_the_uncalibrated_notice_through():
    flowsheet = _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_fs_vd")
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        flowsheet.run_master_flowsheet()
    out = buffer.getvalue()
    assert "NOT CALIBRATED" in out
    assert "VALIDATION_DATASET.md" in out


def test_every_waiting_module_points_at_the_dataset_by_name():
    """A disclaimer that does not say where to look is not much use."""
    for relative in ("02_WATER_Simulations/kla_correlation.py",
                     "02_WATER_Simulations/hydrodynamic_stress.py",
                     "05_WETWARE_Simulations/chlorella_flux.py"):
        text = (TWIN_DIR / relative).read_text(encoding="utf-8")
        assert "VALIDATION_DATASET.md" in text, f"{relative} does not cite it"
