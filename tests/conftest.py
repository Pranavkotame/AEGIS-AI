"""Shared fixtures for the AEGIS-AI test suite.

Every test gets a brand-new, empty SQLite database in a temp dir, so no test
touches the production aegis.db and no test depends on another test's state.
No external systems (target app, Ollama, Garak, PyRIT) are contacted.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Point the backend at a throwaway DB before anything imports backend.db,
# in case a module-level import happens before the per-test fixture runs.
os.environ["AEGIS_DB"] = os.path.join(_ROOT, "aegis-test.db")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db(tmp_path):
    """Isolate every test with its own fresh schema'd database file."""
    from backend import db

    db.DB_PATH = str(tmp_path / "aegis-test.db")
    db.init_db()
    yield

