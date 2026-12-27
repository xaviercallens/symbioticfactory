"""
Symbiotic Factory — Digital Twin regression tests
=================================================
License: GNU GPLv3

These tests pin the behaviour fixed in the "make the twin honest" change:

  * the OpenMDAO model is wired well enough to run to completion;
  * a failing simulation phase makes the orchestrator fail, loudly;
  * an unknown --module value is an error, not an empty success;
  * check_gates.py measures the design point and fails while the gates are
    not met (five of them since the shear gate landed).

Several assertions below deliberately pin the measured design point (EROI
0.0328, O:C 0.247, 39% recovery). ALL of them are BAD. When the physics
changes these tests are expected to fail -- update them together with the
model, and never by loosening the gate.

The EROI figure has moved twice. It was 2.04 when this file was written,
under a definition that counted absorbed sunlight as an energy output and
applied no heat recovery. The physics fixes replaced it with a single
defensible definition (00_Orchestrator/eroi.py), which gave 3.75 and passed.
That 3.75 then turned out to rest on a 200 W parasitic load that could not
deliver the photons the biomass needs: with the load derived from the photon
budget, EROI is 0.0352 and the gate fails. It then fell again, to 0.0328,
once the ethanol stream stopped being 30% of the exhaust CO2 and started
being computed from a catalyst inventory nobody has specified. Five of five
gates now fail.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import sys
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def orchestrator():
    return _load("run_digital_twin.py", "sf_run_digital_twin")


@pytest.fixture(scope="module")
def gates():
    return _load("check_gates.py", "sf_check_gates")


# ---------------------------------------------------------------------------
# Orchestrator: failures must surface
# ---------------------------------------------------------------------------
def test_unknown_module_is_an_error(orchestrator):
    """`--module NOPE` used to print "0 modules / COMPLETE" and exit 0."""
    with pytest.raises(SystemExit) as exc:
        orchestrator.parse_args(["--module", "NOPE"])
    assert exc.value.code == 2


def test_unknown_flag_is_an_error(orchestrator):
    """The Dockerfile used to pass `--mode full`, which was silently ignored."""
    with pytest.raises(SystemExit) as exc:
        orchestrator.parse_args(["--mode", "full"])
    assert exc.value.code == 2


def test_module_filter_is_case_insensitive(orchestrator):
    assert orchestrator.parse_args(["--module", "fire"]).module == "FIRE"


def test_every_registered_phase_uses_a_known_module(orchestrator):
    for _title, path, _func, filters in orchestrator.SIMULATIONS:
        assert filters, f"{path} is registered under no module"
        for name in filters:
            assert name in orchestrator.MODULES, f"{path} uses unknown module {name}"


def test_every_registered_phase_exists_on_disk(orchestrator):
    for _title, path, _func, _filters in orchestrator.SIMULATIONS:
        assert (TWIN_DIR / path).is_file(), f"registered phase is missing: {path}"


def test_load_and_run_reraises(orchestrator, tmp_path):
    """load_and_run used to swallow every exception."""
    script = tmp_path / "boom.py"
    script.write_text("def go():\n    raise RuntimeError('boom')\n")
    with pytest.raises(RuntimeError, match="boom"):
        orchestrator.load_and_run(script, "go")


def test_failing_phase_makes_main_exit_nonzero(orchestrator, tmp_path, monkeypatch, capsys):
    script = tmp_path / "boom.py"
    script.write_text("def go():\n    raise RuntimeError('boom')\n")
    monkeypatch.setattr(orchestrator, "TWIN_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "SIMULATIONS",
                        [("Deliberately failing phase", "boom.py", "go", ["ALL"])])

    assert orchestrator.main([]) == 1
    out = capsys.readouterr().out
    assert "DIGITAL TWIN RUN FAILED" in out
    assert "DIGITAL TWIN RUN COMPLETE" not in out


def test_missing_phase_script_makes_main_exit_nonzero(orchestrator, tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator, "TWIN_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "SIMULATIONS",
                        [("Absent phase", "not_here.py", "go", ["ALL"])])
    assert orchestrator.main([]) == 1


# ---------------------------------------------------------------------------
# Gate check: measures the real design point
# ---------------------------------------------------------------------------
def test_gate_check_measures_the_current_design_point(gates):
    measured = gates.measure()
    # Current design point -- see SIMULATION_REPORT.md.
    # EROI was 3.75 and passing until the lighting load was derived from the
    # photon budget instead of asserted at 200 W (test_energy_carbon.py), and
    # 0.0352 until the ethanol stream was sized by catalyst mass
    # (test_photocatalysis.py).
    assert measured['eroi'] == pytest.approx(0.0328, abs=0.0005)
    assert measured['oc_ratio'] == pytest.approx(0.247, abs=0.001)
    assert measured['recovery_pct'] == pytest.approx(25.2, abs=0.1)


def test_all_six_gates_currently_fail(gates):
    """No gate passes.

    Three gates have been added since this file was written: net operational
    CO2 (energy_carbon.py), shear decidability (hydrodynamic_stress.py) and
    char characterisation (pyrolysis_kinetics.py). The last two are not
    thresholds on a quantity -- they fail while a measurement is absent, and
    the only way to pass them is to take it. The EROI gate went red once the
    lighting load stopped being asserted at 200 W. No threshold was relaxed
    to get here -- see test_gate_thresholds_are_the_documented_ones.
    """
    evaluated = gates.evaluate(gates.measure())
    assert len(evaluated) == 6
    failed = [name for name, _value, passed in evaluated if not passed]
    assert len(failed) == 6, f"expected six failing gates, got {failed}"
    assert any('EROI' in name for name in failed)
    assert any('O:C' in name for name in failed)
    assert any('recovery' in name for name in failed)
    assert any('Net CO2' in name for name in failed)
    assert any('Shear question' in name for name in failed)
    assert any('Char characterised' in name for name in failed)


def test_gate_check_main_exits_nonzero_while_gates_fail(gates):
    assert gates.main() == 1


def test_gate_thresholds_are_the_documented_ones(gates):
    assert gates.EROI_MIN == 3.5
    assert gates.OC_RATIO_MAX == 0.2
    assert gates.RECOVERY_MIN_PCT == 85.0
    assert gates.NET_CO2_MAX_KG_PER_KG == 0.0
    assert gates.REQUIRE_SHEAR_DECIDABLE is True
    assert gates.REQUIRE_CHAR_CHARACTERISED is True


# ---------------------------------------------------------------------------
# OpenMDAO model: must run to completion
# ---------------------------------------------------------------------------
def test_mdo_model_runs_to_completion():
    """It used to raise KeyError: Variable 'co2_flow_rate' not found."""
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    mdo = _load("00_Orchestrator/factory_mdo_model.py", "sf_factory_mdo_model")
    prob = mdo.build_and_run()
    eroi = prob.get_val('eroi')[0]
    assert eroi > 0, "the MDO model produced no EROI"


def test_mdo_design_variables_actually_affect_the_objective():
    """No declared partials meant every derivative was zero.

    The driver then "converged" after a single iteration without changing any
    design variable, which looked like a successful optimization.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    mdo = _load("00_Orchestrator/factory_mdo_model.py", "sf_factory_mdo_totals")
    prob = mdo.build_and_run()
    totals = prob.compute_totals(of=['eroi'], wrt=['led_frequency', 'htl_temp'])
    for key, jac in totals.items():
        assert abs(jac).max() > 0.0, f"d(eroi)/d{key} is zero — partials not declared?"


def test_mdo_does_not_optimize_membrane_area():
    """freshwater_rate is unused downstream, so membrane_area has no gradient.

    It must stay out of the design variables until the water balance is
    actually closed, so that no fake "optimal membrane area" is reported.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text()
    assert "add_design_var('membrane_area'" not in source
