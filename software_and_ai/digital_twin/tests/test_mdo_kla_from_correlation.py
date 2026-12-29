"""The MDO's kLa comes from the correlation, in 1/h, and never from a literal.

WHAT THESE TESTS PIN
--------------------
`kla_correlation.py` exists to remove one number: a kLa of 0.05 declared in
`1/s`. Its own docstring names the two files that carried it --

    idaes_master_flowsheet.py:  self.kla = 0.05  # 1/s
    factory_mdo_model.py:       add_input('kla', val=0.05, units='1/s')

-- and only the first was corrected. `factory_mdo_model.py` went on declaring
`val=0.05, units='1/s'`, and `build_and_run()` never overrode it.

The number is refused by the repository's own guard under BOTH readings of
the unit, which is what makes this unambiguous rather than a matter of taste:

  * read as 180 /h it exceeds the 150 /h design envelope;
  * read as 0.05 /h it is below every measured photobioreactor value, and
    `assert_kla_is_per_hour` flags it as a per-second figure in a per-hour
    field.

What it cost was not the EROI. EROI is very nearly scale-invariant here:
every exported stream and the lighting load both scale with the biomass. What
it cost was the SCALE. At 0.05 /s the transfer capacity is 26.1 kg/hr against
18.0 kg/hr injected, so mass transfer never bound and the model was really
reporting a CUE of `flash_eff x 0.85`. At the correlation's 10.86 /h the
capacity is 1.575 kg/hr and transfer binds hard: the biomass the MDO reports
falls by a factor of about 9.9, and so does everything downstream of it.

`test_the_kla_the_mdo_uses_is_the_one_the_flowsheet_uses` is the one that
matters most: the two system models must not be able to disagree about a
coefficient that one of them derives.
"""
import importlib.util
import io
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]
MDO_SOURCE = TWIN_DIR / "00_Orchestrator" / "factory_mdo_model.py"


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(relative_path if name is None
                                                  else name,
                                                  TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def kla_module():
    return _load("02_WATER_Simulations/kla_correlation.py", "kla_for_mdo_test")


@pytest.fixture(scope="module")
def mdo():
    return _load("00_Orchestrator/factory_mdo_model.py", "mdo_for_kla_test")


@pytest.fixture(scope="module")
def solved(mdo):
    """The MDO run once, quietly. Its printed report is not under test here."""
    with redirect_stdout(io.StringIO()):
        return mdo.build_and_run()


def test_the_mdo_kla_passes_the_repositorys_own_unit_guard(mdo, kla_module):
    """The headline: the value the model carries is one the guard accepts."""
    assert kla_module.assert_kla_is_per_hour(mdo.KLA_PER_HOUR) == pytest.approx(
        mdo.KLA_PER_HOUR)


def test_the_legacy_value_is_refused_under_either_reading(kla_module):
    """0.05 /s is not merely wrong, it is rejected twice over.

    This is what disqualifies it as an input: there is no unit under which
    the repository will carry it.
    """
    legacy = kla_module.LEGACY_ASSERTED_KLA_PER_SECOND

    with pytest.raises(ValueError, match="implausibly low"):
        kla_module.assert_kla_is_per_hour(legacy)

    with pytest.raises(ValueError, match="design envelope"):
        kla_module.assert_kla_is_per_hour(legacy * 3600.0)


def test_the_kla_the_mdo_uses_is_the_one_the_flowsheet_uses(mdo, solved):
    """Two system models, one coefficient. They may not drift apart again."""
    flowsheet = _load("00_Orchestrator/idaes_master_flowsheet.py",
                      "flowsheet_for_kla_test")
    reactor = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)

    assert mdo.KLA_PER_HOUR == pytest.approx(reactor.kla_per_hour, rel=1e-12)
    assert float(solved.get_val('kla', units='1/h')[0]) == pytest.approx(
        reactor.kla_per_hour, rel=1e-12)


def test_the_kla_input_is_declared_in_per_hour_not_per_second(solved):
    """1/s is the unit error that let 180 /h look small. It is gone.

    Read from the built model's metadata rather than from the source, so a
    `units=` changed anywhere OpenMDAO can see it is caught.
    """
    meta = solved.model.get_io_metadata(
        iotypes='input', metadata_keys=['units'], includes=['water.kla'])
    units = next(iter(meta.values()))['units']
    assert units == '1/h', f"MDO declares kLa in {units!r}, expected '1/h'"


def test_no_kla_literal_survives_in_the_mdo_source(mdo):
    """Guard against a literal creeping back in beside the correlation.

    The only places a bare 0.05 may appear are the comments recording what
    was removed and the module constant that re-exports
    `LEGACY_ASSERTED_KLA_PER_SECOND` for these tests -- never an assignment
    or an `add_input` default.
    """
    source = MDO_SOURCE.read_text(encoding='utf-8')

    offenders = [
        line.strip()
        for line in source.splitlines()
        if re.search(r"""kla\s*=\s*[-+]?\d""", line, re.IGNORECASE)
        and not line.lstrip().startswith('#')
    ]
    assert not offenders, (
        "a numeric kLa literal is assigned in factory_mdo_model.py: "
        f"{offenders}. kLa must come from kla_correlation.py.")

    assert mdo.LEGACY_ASSERTED_KLA_PER_SECOND != pytest.approx(
        mdo.KLA_PER_HOUR), (
        "the correlation must not reproduce the asserted figure")


def test_mass_transfer_now_binds_and_the_scale_falls_with_it(mdo, solved):
    """What the correction actually changes: the scale, not the ratio.

    With kLa at 0.05 /s the transfer capacity sat above the injected CO2, so
    the limit never applied. It applies now.
    """
    kla_per_hour = float(solved.get_val('kla', units='1/h')[0])
    volume = float(solved.get_val('reactor_volume')[0])
    saturation = float(solved.get_val('water.co2_saturation_kg_m3')[0])
    injected = float(solved.get_val('co2_flow_rate')[0])

    capacity = (kla_per_hour / 3600.0) * volume * saturation
    assert capacity < injected, (
        "CO2 transfer must be the binding limit at the correlated kLa")

    legacy_capacity = (mdo.LEGACY_ASSERTED_KLA_PER_SECOND * volume
                       * saturation)
    assert legacy_capacity > injected, (
        "the asserted kLa did NOT bind, which is why the scale was wrong")

    # The CO2 that reaches biomass cannot exceed what can be transferred.
    assert float(solved.get_val('co2_absorbed')[0]) <= capacity + 1e-12


def test_the_eroi_gate_is_still_red_after_the_correction(solved):
    """Not a threshold test: a guard that this correction passed no gate.

    The gate is 3.5. The MDO reports about 0.037 before and after, because
    EROI is nearly scale-invariant here -- which is precisely why the kLa
    error could hide for as long as it did.
    """
    eroi = float(solved.get_val('eroi')[0])
    assert eroi < 3.5, (
        f"MDO EROI {eroi} now clears the 3.5 gate; the correction was not "
        "supposed to pass a gate and something else has changed")
