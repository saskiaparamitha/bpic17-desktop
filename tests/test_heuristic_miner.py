from __future__ import annotations

import gc
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pm4py
import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace
from PySide6.QtWidgets import QApplication, QMessageBox

from helpers import event, write_xes
from src.alpha_miner import DiscoveryError
from src.heuristic_miner import ALGORITHM_NAME, run_heuristic_miner
from src.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()
    gc.collect()
    app.processEvents()


def _build_sample_event_log() -> EventLog:
    frame = pd.DataFrame(
        {
            "case:concept:name": ["C1", "C1", "C1", "C2", "C2", "C2"],
            "concept:name": ["A", "B", "C", "A", "B", "D"],
            "time:timestamp": pd.date_range("2024-01-01", periods=6, freq="h"),
        }
    )
    frame = pm4py.format_dataframe(
        frame,
        case_id="case:concept:name",
        activity_key="concept:name",
        timestamp_key="time:timestamp",
    )
    return pm4py.convert_to_event_log(frame)


def test_run_heuristic_miner_default_params():
    log = _build_sample_event_log()
    result = run_heuristic_miner(log)

    assert result["algorithm"] == ALGORITHM_NAME
    assert result["net"] is not None
    assert result["im"] is not None
    assert result["fm"] is not None
    assert result["num_cases"] == 2
    assert result["num_events"] == 6
    assert result["discovery_seconds"] >= 0.0
    assert result["parameters"] == {
        "dependency_threshold": 0.5,
        "and_threshold": 0.65,
        "loop_two_threshold": 0.5,
    }


def test_run_heuristic_miner_custom_params():
    log = _build_sample_event_log()
    result = run_heuristic_miner(
        log,
        dependency_threshold=0.75,
        and_threshold=0.8,
        loop_two_threshold=0.4,
        is_subset=True,
        subset_note="Filtered subset",
    )

    assert result["parameters"] == {
        "dependency_threshold": 0.75,
        "and_threshold": 0.8,
        "loop_two_threshold": 0.4,
    }
    assert result["is_subset"] is True
    assert result["subset_note"] == "Filtered subset"


def test_run_heuristic_miner_invalid_inputs():
    with pytest.raises(DiscoveryError, match="belum dimuat"):
        run_heuristic_miner(None)

    with pytest.raises(DiscoveryError, match="kosong"):
        run_heuristic_miner(EventLog())

    bad_trace = Trace([Event({"time:timestamp": pd.Timestamp("2024-01-01")})])
    with pytest.raises(DiscoveryError, match="concept:name"):
        run_heuristic_miner(EventLog([bad_trace]))

    log = _build_sample_event_log()
    with pytest.raises(DiscoveryError, match="dependency_threshold"):
        run_heuristic_miner(log, dependency_threshold=-0.1)
    with pytest.raises(DiscoveryError, match="and_threshold"):
        run_heuristic_miner(log, and_threshold=1.5)


def test_main_window_run_heuristic_discovery(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))

    traces = [
        {
            "case_id": "H1",
            "events": [
                event("Register", "2024-01-01T08:00:00+00:00"),
                event("Approve", "2024-01-01T09:00:00+00:00"),
            ],
        },
        {
            "case_id": "H2",
            "events": [
                event("Register", "2024-01-01T10:00:00+00:00"),
                event("Reject", "2024-01-01T11:00:00+00:00"),
            ],
        },
    ]
    xes_path = write_xes(tmp_path, traces, "heuristic_sample.xes")

    win = MainWindow()
    try:
        win.load_xes_file(xes_path)
        deadline = time.monotonic() + 10.0
        while win._active_worker is not None or win._prepared_info is None:
            qapp.processEvents()
            assert time.monotonic() < deadline
            time.sleep(0.01)

        win.spin_heur_dep.setValue(0.60)
        win.run_heuristic_discovery()
        deadline = time.monotonic() + 10.0
        while win._active_worker is not None or "Heuristic Miner" not in win.get_discovery_results():
            qapp.processEvents()
            assert time.monotonic() < deadline
            time.sleep(0.01)

        results = win.get_discovery_results()
        assert "Heuristic Miner" in results
        assert results["Heuristic Miner"]["parameters"]["dependency_threshold"] == 0.60
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()
