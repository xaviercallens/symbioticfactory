"""
Symbiotic Factory — pytest path setup for the `twin` package
===========================================================
License: GNU GPLv3

`software_and_ai/digital_twin/twin/` is a real importable package, unlike the
numbered simulation directories beside it, which every other test in here
reaches through `importlib.util.spec_from_file_location`. CI runs

    pytest software_and_ai/digital_twin/tests

from the repository root, so `digital_twin` itself is not on sys.path and
`import twin` would fail. This puts it there, once, for the whole session.

It does NOT touch how the existing tests load the numbered directories. Those
keep their `_load` helpers.
"""

import sys
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]

if str(TWIN_DIR) not in sys.path:
    sys.path.insert(0, str(TWIN_DIR))


@pytest.fixture(scope="session")
def organism():
    """Arthrospira platensis with Cornet and Dussap's published parameters."""
    from twin import organism as organism_module
    return organism_module.arthrospira_platensis()


@pytest.fixture(scope="session")
def vessel():
    """The project's 1000 L vessel: 702.8 mm diameter, lit radially."""
    from twin import geometry, units as u
    return geometry.cylinder_radial(0.7028 * u.M, 1000.0 * u.LITRE)
