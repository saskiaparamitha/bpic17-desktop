"""
Unit test modul evaluasi Soundness (F11) & Kualitas Model (F12) — Anggota 5.

Menguji:
- Evaluasi Alpha Miner dan Inductive Miner pada event log sintetis (sound, loop, unsound)
- Penanganan tepat tuple `(bool, diagnostics)` dari `pm4py.check_soundness`
- Perhitungan `log_fitness`, `precision`, `generalization`, dan `simplicity`
- Penanganan kegagalan per metrik -> status `N/A` + `error_reason` (bukan 0)
- Pelestarian metadata eksperimen (`algorithm`, `parameters`, `num_cases`, `num_events`,
  `pm4py_version`, `discovery_seconds`, `is_subset`, `subset_note`)
- Non-mutasi `event_log`, ekspor CSV evaluasi, dan `ModelEvaluationWorker`
"""

from __future__ import annotations

import copy
import os
import time
from datetime import datetime, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pm4py
import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace
from pm4py.objects.petri_net.obj import Marking, PetriNet
from PySide6.QtWidgets import QApplication

from src.alpha_miner import run_alpha_miner
from src.inductive_miner import run_inductive_miner
from src.model_evaluation import (
    EvaluationError,
    build_interpretation_notes,
    evaluate_all_models,
    evaluate_discovery_result,
    evaluate_soundness,
    export_evaluation_csv,
)
from src.workers import ModelEvaluationWorker


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_sample_log() -> EventLog:
    traces_data = [
        ("C1", ["ER Registration", "ER Triage", "CRP", "Release A"]),
        ("C2", ["ER Registration", "ER Triage", "Leucocytes", "CRP", "Release B"]),
        ("C3", ["ER Registration", "ER Sepsis Triage", "IV Liquid", "Release A"]),
        ("C4", ["ER Registration", "ER Triage", "CRP", "Leucocytes", "Release A"]),
    ]
    log = EventLog()
    for cid, acts in traces_data:
        trace = Trace(attributes={"concept:name": cid})
        for idx, act in enumerate(acts):
            trace.append(
                Event(
                    {
                        "concept:name": act,
                        "time:timestamp": datetime(2020, 1, 1, idx, 0, tzinfo=timezone.utc),
                    }
                )
            )
        log.append(trace)
    return log


def test_evaluate_alpha_and_inductive_models_returns_all_metrics_and_metadata():
    log = _make_sample_log()
    snapshot_before = [
        (t.attributes.get("concept:name"), [e.get("concept:name") for e in t])
        for t in log
    ]

    alpha_res = run_alpha_miner(log, is_subset=True, subset_note="Subset uji 4 case")
    ind_res = run_inductive_miner(log, noise_threshold=0.0, is_subset=True, subset_note="Subset uji 4 case")

    evals = evaluate_all_models(
        {"Alpha Miner": alpha_res, "Inductive Miner": ind_res},
        log,
    )

    assert set(evals.keys()) == {"Alpha Miner", "Inductive Miner"}

    # Inductive Miner harus Sound dan memiliki metrik numerik valid dalam [0, 1]
    ind_ev = evals["Inductive Miner"]
    assert ind_ev["algorithm"] == "Inductive Miner"
    assert ind_ev["parameters"] == {"noise_threshold": 0.0}
    assert ind_ev["num_cases"] == 4
    assert ind_ev["num_events"] == 18
    assert ind_ev["is_subset"] is True
    assert ind_ev["subset_note"] == "Subset uji 4 case"
    assert ind_ev["discovery_seconds"] >= 0.0
    assert ind_ev["evaluation_seconds"] >= 0.0
    assert ind_ev["soundness"]["value"] is True
    assert ind_ev["soundness"]["display"] == "Sound"

    for key in ("fitness", "precision", "generalization", "simplicity"):
        metric = ind_ev[key]
        assert metric["status"] == "OK"
        assert isinstance(metric["value"], float)
        assert 0.0 <= metric["value"] <= 1.0
        assert metric["error_reason"] is None

    # Alpha Miner tetap terevaluasi lengkap dengan label dan parameter default
    alpha_ev = evals["Alpha Miner"]
    assert alpha_ev["algorithm"] == "Alpha Miner"
    assert alpha_ev["parameters"] == {"setting": "default"}
    assert alpha_ev["soundness"]["display"] in ("Sound", "Not Sound", "N/A")

    # Log asli tidak bermutasi selama evaluasi
    snapshot_after = [
        (t.attributes.get("concept:name"), [e.get("concept:name") for e in t])
        for t in log
    ]
    assert snapshot_after == snapshot_before


def test_soundness_handles_tuple_false_and_unsound_net():
    # Bangun Petri net dengan dua final marking (tidak sound)
    net = PetriNet("unsound")
    p_start = PetriNet.Place("start")
    p_end1 = PetriNet.Place("end1")
    p_end2 = PetriNet.Place("end2")
    net.places.update({p_start, p_end1, p_end2})
    im = Marking({p_start: 1})
    fm = Marking({p_end1: 1, p_end2: 1})

    res = evaluate_soundness(net, im, fm)
    assert res["status"] == "Not Sound"
    assert res["value"] is False
    assert res["display"] == "Not Sound"
    assert isinstance(res["details"]["diagnostic_messages"], list)


def test_failed_metric_reports_na_with_reason_never_zero(monkeypatch):
    log = _make_sample_log()
    ind_res = run_inductive_miner(log, noise_threshold=0.0)

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulasi kegagalan precision replay")

    def _boom_sound(*args, **kwargs):
        raise ValueError("Simulasi net bukan workflow net")

    monkeypatch.setattr(pm4py, "precision_token_based_replay", _boom)
    monkeypatch.setattr(pm4py, "check_soundness", _boom_sound)

    ev = evaluate_discovery_result(ind_res, log)

    # Metrik yang gagal harus N/A + alasan, BUKAN 0
    assert ev["precision"]["status"] == "N/A"
    assert ev["precision"]["display"] == "N/A"
    assert ev["precision"]["value"] is None
    assert "Simulasi kegagalan precision replay" in (ev["precision"]["error_reason"] or "")

    assert ev["soundness"]["status"] == "N/A"
    assert ev["soundness"]["display"] == "N/A"
    assert ev["soundness"]["value"] is None
    assert "Simulasi net bukan workflow net" in (ev["soundness"]["error_reason"] or "")

    # Metrik lainnya tetap terhitung normal
    assert ev["fitness"]["status"] == "OK"
    assert isinstance(ev["fitness"]["value"], float)
    assert ev["simplicity"]["status"] == "OK"
    assert isinstance(ev["simplicity"]["value"], float)

    notes = build_interpretation_notes({"Inductive Miner": ev})
    joined = "\n".join(notes)
    assert "Precision = N/A" in joined
    assert "Soundness = N/A" in joined


def test_export_evaluation_csv_preserves_na_and_metadata(tmp_path, monkeypatch):
    log = _make_sample_log()
    alpha_res = run_alpha_miner(log)
    ind_res = run_inductive_miner(log, noise_threshold=0.0)

    monkeypatch.setattr(
        pm4py,
        "generalization_tbr",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("gen error")),
    )
    evals = evaluate_all_models({"Alpha Miner": alpha_res, "Inductive Miner": ind_res}, log)

    csv_path = export_evaluation_csv(evals, tmp_path / "eval_summary.csv")
    assert csv_path.is_file()
    df = pd.read_csv(csv_path, encoding="utf-8-sig", keep_default_na=False)
    assert len(df) == 2
    assert set(df["algorithm"]) == {"Alpha Miner", "Inductive Miner"}
    assert all(val == "N/A" for val in df["generalization"])
    assert all("gen error" in reason for reason in df["na_reasons"])


def test_evaluation_rejects_empty_or_invalid_inputs():
    log = _make_sample_log()
    with pytest.raises(EvaluationError):
        evaluate_all_models({}, log)
    with pytest.raises(EvaluationError):
        evaluate_discovery_result({"algorithm": "Alpha", "net": None}, log)
    ind_res = run_inductive_miner(log)
    with pytest.raises(EvaluationError):
        evaluate_discovery_result(ind_res, EventLog())


def test_model_evaluation_worker_emits_succeeded_and_failed(qapp):
    log = _make_sample_log()
    ind_res = run_inductive_miner(log)

    worker_ok = ModelEvaluationWorker({"Inductive Miner": copy.copy(ind_res)}, log)
    results_box: list[dict] = []
    errors_box: list[str] = []
    worker_ok.succeeded.connect(results_box.append)
    worker_ok.failed.connect(errors_box.append)
    worker_ok.start()

    deadline = time.monotonic() + 10.0
    while worker_ok.isRunning():
        qapp.processEvents()
        assert time.monotonic() < deadline
        time.sleep(0.01)
    qapp.processEvents()

    assert not errors_box
    assert len(results_box) == 1
    assert "Inductive Miner" in results_box[0]
    assert results_box[0]["Inductive Miner"]["soundness"]["display"] == "Sound"

    worker_bad = ModelEvaluationWorker({}, log)
    err_box2: list[str] = []
    worker_bad.failed.connect(err_box2.append)
    worker_bad.start()
    deadline = time.monotonic() + 5.0
    while worker_bad.isRunning():
        qapp.processEvents()
        assert time.monotonic() < deadline
        time.sleep(0.01)
    qapp.processEvents()
    assert len(err_box2) == 1
