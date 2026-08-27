"""Smoke test.

Proves the src/ layout resolves: `sti` lives at src/sti, so it is only
importable if uv installed the project into the venv. If this fails with
ModuleNotFoundError, the editable install is broken — not your code.
"""

from sti import __version__


def test_package_is_importable_and_versioned() -> None:
    assert __version__ == "0.1.0"
