"""Every CI job must install what the code it runs imports.

This exists because the Design Gates job once crashed in an import and
evaluated NO gate, while still exiting non-zero -- so from outside, a real
design regression and a missing package looked exactly the same. The gate
job is this project's honesty mechanism; an inert gate is worse than a red
one, because it still looks like a verdict.
"""
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = REPO_ROOT / ".github/workflows/digital_twin_ci.yml"
TWIN_DIR = Path(__file__).resolve().parent.parent

#: Modules check_gates.py loads, directly or through the flowsheet.
GATE_LOADED_MODULES = (
    "00_Orchestrator/idaes_master_flowsheet.py",
    "00_Orchestrator/energy_carbon.py",
    "02_WATER_Simulations/hydrodynamic_stress.py",
    "00_Orchestrator/eroi.py",
    "03_TERRE_Simulations/pyrolysis_kinetics.py",
    "04_FIRE_Simulations/heat_exchanger_model.py",
)

#: Third-party packages that are not in the standard library.
THIRD_PARTY = {"numpy", "scipy", "matplotlib", "pandas", "iapws", "openmdao",
               "pytest", "yaml", "sklearn", "cantera", "cobra", "meep"}


@pytest.fixture(scope="module")
def workflow_text():
    return WORKFLOW.read_text(encoding="utf-8")


def _job_blocks(text):
    """Split the workflow into one text block per job, crudely but stably."""
    blocks, current, name = {}, [], None
    for line in text.splitlines():
        match = re.match(r"^  ([a-z0-9-]+):\s*$", line)
        if match:
            if name:
                blocks[name] = "\n".join(current)
            name, current = match.group(1), []
        elif name:
            current.append(line)
    if name:
        blocks[name] = "\n".join(current)
    return blocks


def test_the_workflow_still_defines_the_gate_job(workflow_text):
    assert "design-gates" in _job_blocks(workflow_text)


def test_the_gate_job_installs_iapws(workflow_text):
    """check_gates.py -> flowsheet -> heat_exchanger_model.py -> IAPWS97.

    That import is deliberately hard: the module refuses to fall back on
    hard-coded cp and U, which is the defect it was written to remove. So
    the job that runs it has to install the package.
    """
    gates = _job_blocks(workflow_text)["design-gates"]
    assert "pip install" in gates
    assert "iapws" in gates, (
        "the Design Gates job does not install iapws; it will crash in the "
        "import and evaluate no gate at all")


def test_every_module_the_gate_loads_still_exists():
    """If one is renamed, this test says so before CI does."""
    for relative in GATE_LOADED_MODULES:
        assert (TWIN_DIR / relative).is_file(), relative


def test_the_hard_iapws_import_is_still_hard():
    """Guards the other direction: nobody may 'fix' this by stubbing it.

    Making the import optional would let the heat exchanger fall back to
    invented constants and the gate would go green on fiction.
    """
    source = (TWIN_DIR
              / "04_FIRE_Simulations/heat_exchanger_model.py").read_text(
        encoding="utf-8")
    assert "from iapws import IAPWS97" in source
    assert "raise ImportError" in source
    # No silent fallback: the except branch must not assign a default.
    assert "IAPWS97 = None" not in source


def test_each_gate_loaded_module_imports_only_installed_packages(
        workflow_text):
    """The general form of the bug, not just the one instance of it."""
    gates = _job_blocks(workflow_text)["design-gates"]
    installed = {pkg for pkg in THIRD_PARTY if pkg in gates}

    missing = {}
    for relative in GATE_LOADED_MODULES:
        source = (TWIN_DIR / relative).read_text(encoding="utf-8")
        for match in re.finditer(r"^\s*(?:from|import)\s+([a-zA-Z_][\w]*)",
                                 source, re.M):
            package = match.group(1)
            if package in THIRD_PARTY and package not in installed:
                missing.setdefault(relative, set()).add(package)

    assert not missing, (
        f"the Design Gates job does not install: {missing}. Add the package "
        f"to the job; do not stub the import or skip the check.")
