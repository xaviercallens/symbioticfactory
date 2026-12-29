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
    """No declared partials meant EVERY derivative was zero.

    The driver then "converged" after a single iteration without changing any
    design variable, which looked like a successful optimization. That is the
    defect this test exists to catch, and the signature of it is that no
    design variable has a gradient.

    Which variable can establish that is not a free choice, and the obvious
    reading is wrong. These totals are taken AT the optimum, where a variable
    that converged into the interior has a gradient of zero BY DEFINITION --
    that is what an interior optimum is. `pyrolysis_temp` is in exactly that
    state, two degrees inside its upper bound, so its zero says the optimizer
    worked, not that the partials are missing. The variable that can tell
    the two apart is one held AGAINST a bound, where the gradient is nonzero
    and the limit is what stops it: `htl_temp`.

    `led_frequency` is a third case, checked below: its derivative is zero
    everywhere, for a reason in the model rather than a missing declaration.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    mdo = _load("00_Orchestrator/factory_mdo_model.py", "sf_factory_mdo_totals")
    prob = mdo.build_and_run()

    totals = prob.compute_totals(of=['eroi'], wrt=['htl_temp'])
    (jac,) = totals.values()
    assert abs(jac).max() > 0.0, (
        "d(eroi)/d(htl_temp) is zero while htl_temp sits on its upper bound. "
        "A variable pinned by a limit has a gradient; zero here means the "
        "partials are not declared, which is the defect this test exists for.")

    # And the interior variable's zero is cross-checked against the thing
    # that makes it legitimate: distance from both of its bounds.
    interior = prob.compute_totals(of=['eroi'], wrt=['pyrolysis_temp'])
    (interior_jac,) = interior.values()
    pyrolysis = float(prob.get_val('pyrolysis_temp')[0])
    span = 873.15 - 673.15
    assert abs(pyrolysis - 873.15) > 1e-3 * span
    assert abs(pyrolysis - 673.15) > 1e-3 * span
    assert abs(interior_jac).max() == pytest.approx(0.0, abs=1e-9)


def test_the_led_frequency_has_no_gradient_and_the_model_says_why():
    """The LED frequency is inert, and that is a finding, not a regression.

    Two things had to be true at once for it to matter, and neither is:

      * the biomass would have to be set by the carbon the sparger delivers,
        since `flash_eff` acts on the dissolved CO2. Once the declared
        reactor volume commands the biomass, the biological ceiling binds
        some 292x lower and `flash_eff` no longer reaches the output;
      * the growth correlation would have to depend on the frequency. It
        does not: `chlorella_flux.py` prints, in its own run, that with mu
        bounded by the measured maximum the flashing-light enhancement
        saturates against that ceiling at every frequency from 1 to 100 Hz.

    So the 25 Hz setpoint the ESP32 firmware drives is now supported by
    neither system model and contradicted by neither: it simply does
    nothing in either. Settling it needs the measurement in
    VALIDATION_DATASET.md. OpenMDAO reports the same conclusion in its own
    voice as a DerivativesWarning naming `led_frequency`.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    mdo = _load("00_Orchestrator/factory_mdo_model.py", "sf_factory_mdo_led")
    prob = mdo.build_and_run()
    totals = prob.compute_totals(of=['eroi'], wrt=['led_frequency'])
    (jac,) = totals.values()
    assert abs(jac).max() == 0.0, (
        "d(eroi)/d(led_frequency) is no longer zero. If the growth model has "
        "gained a frequency dependence, or the carbon supply has become the "
        "binding constraint again, this test should be rewritten -- not the "
        "model bent back to match it.")


def test_mdo_does_not_optimize_membrane_area():
    """freshwater_rate is unused downstream, so membrane_area has no gradient.

    It must stay out of the design variables until the water balance is
    actually closed, so that no fake "optimal membrane area" is reported.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text()
    assert "add_design_var('membrane_area'" not in source
