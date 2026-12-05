"""
Unit test mandiri untuk modul Inductive Miner (Anggota 3 — Fitur F09b).

Menguji:
1. Pembentukan Petri net (net, im, fm) dan kelengkapan kontrak DiscoveryResult
   dengan parameter baseline noise_threshold = 0.0.
2. Konsistensi input dan non-mutasi event_log saat dijalankan bersama Alpha Miner
   (label algoritma terpisah tegas, jumlah case/event identik).
3. Penanganan struktur loop/opsional (silent transitions tau) dan akurasi ringkasan
   Petri net & initial/final marking.
4. Penanganan kondisi gagal/error (None, log kosong, 0 event, aktivitas kosong,
   noise_threshold tidak valid, dan kegagalan internal PM4Py).
5. Eksekusi background worker InductiveMinerWorker (PySide6 offscreen).
"""

from __future__ import annotations

from datetime import datetime, timedelta
import os
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace
from PySide6.QtWidgets import QApplication

from src.alpha_miner import run_alpha_miner
from src.inductive_miner import (
    ALGORITHM_NAME,
    DEFAULT_NOISE_THRESHOLD,
    DiscoveryError,
    InductiveMinerWorker,
    format_marking,
    run_inductive_miner,
    summarize_petri_net,
)


def _make_log(trace_sequences: list[list[str]]) -> EventLog:
    """Membuat objek EventLog PM4Py sintetis dengan timestamp valid yang terurut."""
    log = EventLog()
    base_time = datetime(2025, 1, 1, 8, 0, 0)
    for case_idx, activities in enumerate(trace_sequences, start=1):
        trace = Trace(attributes={"concept:name": f"CASE_{case_idx:03d}"})
        for ev_idx, act in enumerate(activities):
            trace.append(
                Event(
                    {
                        "concept:name": act,
                        "time:timestamp": base_time + timedelta(days=case_idx, hours=ev_idx),
                        "lifecycle:transition": "complete",
                    }
                )
            )
        log.append(trace)
    return log


def _snapshot_log(event_log: EventLog) -> list[tuple[str, list[tuple[str, datetime]]]]:
    """Menangkap struktur utuh event log untuk memverifikasi tidak terjadi mutasi."""
    return [
        (
            str(trace.attributes.get("concept:name")),
            [(str(ev["concept:name"]), ev["time:timestamp"]) for ev in trace],
        )
        for trace in event_log
    ]


# =========================================================================
# TEST 1: MODEL PETRI NET & KELENGKAPAN KONTRAK DISCOVERYRESULT
# =========================================================================
def test_inductive_returns_valid_petri_net_and_contract_metadata():
    log = _make_log(
        [
            ["ER Registration", "ER Triage", "CRP", "Release A"],
            ["ER Registration", "ER Triage", "Leucocytes", "Release A"],
            ["ER Registration", "ER Triage", "CRP", "Leucocytes", "Release A"],
        ]
    )

    result = run_inductive_miner(log)

    expected_keys = {
        "algorithm",
        "parameters",
        "net",
        "im",
        "fm",
        "num_cases",
        "num_events",
        "pm4py_version",
        "discovery_seconds",
    }
    # Kontrak dapat diperluas (mis. is_subset, subset_note) tanpa merusak kunci inti.
    assert expected_keys <= set(result.keys())
    assert result.get("is_subset", False) is False
    assert result.get("subset_note") is None
    assert result["algorithm"] == ALGORITHM_NAME == "Inductive Miner"
    assert result["parameters"] == {"noise_threshold": DEFAULT_NOISE_THRESHOLD}
    assert result["parameters"]["noise_threshold"] == 0.0
    assert result["net"] is not None
    assert len(result["net"].places) > 0
    assert len(result["net"].transitions) > 0
    assert len(result["net"].arcs) > 0
    assert len(result["im"]) > 0
    assert len(result["fm"]) > 0
    assert result["num_cases"] == 3
    assert result["num_events"] == 13
    assert result["pm4py_version"]
    assert isinstance(result["discovery_seconds"], float)
    assert result["discovery_seconds"] >= 0.0


# =========================================================================
# TEST 2: KONSISTENSI DATA & NON-MUTASI BERSAMA ALPHA MINER
# =========================================================================
def test_inductive_and_alpha_share_identical_input_without_mutation():
    log = _make_log(
        [
            ["A", "B", "C", "D"],
            ["A", "C", "B", "D"],
            ["A", "B", "C", "D"],
        ]
    )
    before_snapshot = _snapshot_log(log)

    alpha_res = run_alpha_miner(log)
    inductive_res = run_inductive_miner(log, noise_threshold=0.0)

    assert _snapshot_log(log) == before_snapshot
    assert alpha_res["algorithm"] == "Alpha Miner"
    assert inductive_res["algorithm"] == "Inductive Miner"
    assert alpha_res["algorithm"] != inductive_res["algorithm"]
    assert inductive_res["num_cases"] == alpha_res["num_cases"] == 3
    assert inductive_res["num_events"] == alpha_res["num_events"] == 12
    assert set(inductive_res.keys()) == set(alpha_res.keys())


# =========================================================================
# TEST 3: STRUKTUR LOOP / OPSIONAL (SILENT TRANSITIONS) & RINGKASAN MARKING
# =========================================================================
def test_inductive_handles_loop_and_summarizes_petri_net_markings():
    log = _make_log(
        [
            ["Start", "Check", "End"],
            ["Start", "Check", "Check", "End"],
            ["Start", "End"],
        ]
    )
    result = run_inductive_miner(log, noise_threshold=0.0)
    summary = summarize_petri_net(result["net"], result["im"], result["fm"])

    assert summary["place_count"] == len(result["net"].places)
    assert summary["transition_count"] == (
        summary["visible_transition_count"] + summary["silent_transition_count"]
    )
    assert summary["visible_transition_labels"] == ["Check", "End", "Start"]
    # Aktivitas opsional & loop pada Inductive Miner membentuk silent transition (tau)
    assert summary["silent_transition_count"] >= 1
    assert summary["arc_count"] == len(result["net"].arcs)
    assert sum(format_marking(result["im"]).values()) >= 1
    assert sum(format_marking(result["fm"]).values()) >= 1
    assert summary["initial_marking_str"] != "(kosong)"
    assert summary["final_marking_str"] != "(kosong)"


# =========================================================================
# TEST 4: PENANGANAN KONDISI GAGAL & VALIDASI PARAMETER
# =========================================================================
def test_inductive_error_handling_none_empty_and_missing_activity():
    with pytest.raises(DiscoveryError, match="belum dimuat"):
        run_inductive_miner(None)

    with pytest.raises(DiscoveryError, match="kosong"):
        run_inductive_miner(EventLog())

    empty_traces_log = EventLog([Trace(attributes={"concept:name": "C1"})])
    with pytest.raises(DiscoveryError, match="tidak memiliki event"):
        run_inductive_miner(empty_traces_log)

    bad_event_log = EventLog(
        [
            Trace(
                [Event({"concept:name": "   ", "time:timestamp": datetime(2025, 1, 1)})],
                attributes={"concept:name": "C1"},
            )
        ]
    )
    with pytest.raises(DiscoveryError, match="concept:name"):
        run_inductive_miner(bad_event_log)


@pytest.mark.parametrize("bad_threshold", [-0.1, 1.01, float("nan"), "0.0", True])
def test_inductive_rejects_invalid_noise_threshold(bad_threshold):
    log = _make_log([["A", "B"]])
    with pytest.raises(DiscoveryError, match="noise_threshold"):
        run_inductive_miner(log, noise_threshold=bad_threshold)


def test_inductive_wraps_internal_pm4py_exception():
    log = _make_log([["A", "B"]])
    with patch(
        "src.inductive_miner.pm4py.discover_petri_net_inductive",
        side_effect=RuntimeError("simulated pm4py failure"),
    ):
        with pytest.raises(DiscoveryError, match="simulated pm4py failure"):
            run_inductive_miner(log)


# =========================================================================
# TEST 5: BACKGROUND WORKER (INDUCTIVEMINERWORKER)
# =========================================================================
def test_inductive_miner_worker_emits_succeeded_and_failed():
    app = QApplication.instance() or QApplication([])
    log = _make_log([["A", "B"], ["A", "C", "B"]])

    captured: dict[str, object] = {}
    worker = InductiveMinerWorker(log, noise_threshold=0.0)
    worker.succeeded.connect(lambda res: captured.setdefault("ok", res))
    worker.failed.connect(lambda err: captured.setdefault("err", err))
    worker.start()

    deadline = time.monotonic() + 10.0
    while worker.isRunning() or ("ok" not in captured and "err" not in captured):
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError("Timeout menunggu InductiveMinerWorker selesai.")
        time.sleep(0.01)

    assert "err" not in captured
    assert "ok" in captured
    res = captured["ok"]
    assert res["algorithm"] == "Inductive Miner"
    assert res["parameters"] == {"noise_threshold": 0.0}
    assert res["is_subset"] is False

    # Uji sinyal failed ketika log kosong
    fail_captured: dict[str, str] = {}
    bad_worker = InductiveMinerWorker(EventLog(), noise_threshold=0.0)
    bad_worker.failed.connect(lambda err: fail_captured.setdefault("err", err))
    bad_worker.start()

    deadline = time.monotonic() + 10.0
    while bad_worker.isRunning() or "err" not in fail_captured:
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError("Timeout menunggu bad InductiveMinerWorker selesai.")
        time.sleep(0.01)

    assert "kosong" in fail_captured["err"]


def test_inductive_supports_subset_metadata():
    log = _make_log([["A", "B"], ["A", "B"]])
    res = run_inductive_miner(log, is_subset=True, subset_note="subset Sepsis 200")
    assert res["is_subset"] is True
    assert res["subset_note"] == "subset Sepsis 200"
