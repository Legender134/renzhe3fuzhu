"""Shared pytest configuration, path setup, isolation, and unit/native auto-marking."""
from __future__ import annotations

import os
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SRC = str(ROOT / "app/src/main/python")
TESTS_DIR = str(ROOT / "tests")

for entry in (PYTHON_SRC, TESTS_DIR):
    if entry not in sys.path:
        sys.path.insert(0, entry)

# When callers opt into native MaaFramework tests via MAA_NATIVE_DIR, ensure
# standalone `import maa` uses the same native library directory instead of
# failing on a missing bundled `app/src/main/python/maa/bin`.
_maa_native_dir = os.environ.get("MAA_NATIVE_DIR")
if _maa_native_dir:
    os.environ.setdefault("MAAFW_BINARY_PATH", _maa_native_dir)


def _item_is_native(item: pytest.Item) -> bool:
    path = Path(str(getattr(item, "path", getattr(item, "fspath", ""))))
    stem = path.stem.lower()
    if stem.endswith("_native") or stem.startswith("test_native_"):
        return True
    fixturenames = getattr(item, "fixturenames", ())
    if any("native" in name.lower() for name in fixturenames):
        return True
    if "native" in item.name.lower():
        return True
    for marker in item.iter_markers(name="skipif"):
        reason = str(marker.kwargs.get("reason", "")).lower()
        if "native" in reason or "maa_native_dir" in reason:
            return True
    return False


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Tag every collected test as either ``native`` or ``unit`` automatically."""
    for item in items:
        if item.get_closest_marker("native") is not None:
            continue
        if _item_is_native(item):
            item.add_marker(pytest.mark.native)
        elif item.get_closest_marker("unit") is None:
            item.add_marker(pytest.mark.unit)


@pytest.fixture(autouse=True)
def _isolate_duel_modes_box():
    """Prevent per-test mutations of ``test_duel_modes.BOX`` from leaking across tests."""
    mod = sys.modules.get("test_duel_modes")
    before = dict(mod.BOX) if mod is not None and isinstance(getattr(mod, "BOX", None), dict) else None
    yield
    mod_after = sys.modules.get("test_duel_modes")
    if before is not None and mod_after is not None and isinstance(getattr(mod_after, "BOX", None), dict):
        mod_after.BOX.clear()
        mod_after.BOX.update(before)


@pytest.fixture
def verified_session_factory():
    """Return a factory creating real ``BridgeSession`` instances over ``FakeAndroidBridge``."""
    from _support.session import make_verified_session

    return make_verified_session
