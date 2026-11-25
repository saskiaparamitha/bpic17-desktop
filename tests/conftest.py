"""
Konfigurasi bersama pengujian BPIC17 Desktop.

Menambahkan root repository ke sys.path agar modul `src` dapat diimpor dari
direktori kerja mana pun. Helper pembuat XES ada di tests/helpers.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from helpers import write_xes  # noqa: E402


@pytest.fixture
def xes_writer(tmp_path):
    """Fixture yang mengembalikan fungsi penulis XES berakar pada tmp_path."""

    def _write(traces: list[dict], filename: str = "synthetic.xes") -> Path:
        return write_xes(tmp_path, traces, filename)

    return _write
