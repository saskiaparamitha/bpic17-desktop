from datetime import datetime, timedelta
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace
from PySide6.QtWidgets import QApplication

from src.alpha_miner import DiscoveryError, run_alpha_miner
from src.workers import AlphaMinerWorker


def _make_log(traces):
    log = EventLog()
    base = datetime(2025, 1, 1, 8, 0, 0)
    for i, acts in enumerate(traces):
        trace = Trace(attributes={"concept:name": f"case{i}"})
        for j, act in enumerate(acts):
            trace.append(
                Event(
                    {
                        "concept:name": act,
                        "time:timestamp": base + timedelta(days=i, hours=j),
                        "lifecycle:transition": "complete",
                    }
                )
            )
        log.append(trace)
    return log


def test_alpha_returns_model_and_metadata():
    log = _make_log([["A", "B", "C"], ["A", "C", "B", "D"], ["A", "B", "C", "D"]])
    result = run_alpha_miner(log)
    assert result["algorithm"] == "Alpha Miner"
    assert result["parameters"] == {"setting": "default"}
    assert result["net"] is not None and result["im"] and result["fm"]
    assert result["num_cases"] == 3
    assert result["num_events"] == 11
    assert result["discovery_seconds"] >= 0
    assert result["pm4py_version"]
    assert result["is_subset"] is False
    assert result["subset_note"] is None


def test_alpha_supports_subset_metadata():
    log = _make_log([["A", "B"], ["A", "B"]])
    result = run_alpha_miner(
        log,
        is_subset=True,
        subset_note="2 case pertama",
    )
    assert result["is_subset"] is True
    assert result["subset_note"] == "2 case pertama"


def test_empty_log_raises_clear_error():
    with pytest.raises(DiscoveryError, match="kosong"):
        run_alpha_miner(EventLog())


def test_none_log_raises_clear_error():
    with pytest.raises(DiscoveryError):
        run_alpha_miner(None)


def test_alpha_miner_worker_emits_succeeded_and_failed():
    app = QApplication.instance() or QApplication([])
    log = _make_log([["A", "B"], ["A", "C", "B"]])

    captured: dict[str, object] = {}
    worker = AlphaMinerWorker(log, is_subset=True, subset_note="uji worker")
    worker.succeeded.connect(lambda res: captured.setdefault("ok", res))
    worker.failed.connect(lambda err: captured.setdefault("err", err))
    worker.start()

    deadline = time.monotonic() + 10.0
    while worker.isRunning() or ("ok" not in captured and "err" not in captured):
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError("Timeout menunggu AlphaMinerWorker selesai.")
        time.sleep(0.01)

    assert "err" not in captured
    assert "ok" in captured
    assert captured["ok"]["algorithm"] == "Alpha Miner"
    assert captured["ok"]["is_subset"] is True
    assert captured["ok"]["subset_note"] == "uji worker"
