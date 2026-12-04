import pytest
from pm4py.objects.log.obj import Event, EventLog, Trace

from src.alpha_miner import DiscoveryError, run_alpha_miner


def _make_log(traces):
    log = EventLog()
    for i, acts in enumerate(traces):
        trace = Trace(attributes={"concept:name": f"case{i}"})
        for j, act in enumerate(acts):
            trace.append(Event({"concept:name": act, "time:timestamp": None}))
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


def test_empty_log_raises_clear_error():
    with pytest.raises(DiscoveryError, match="kosong"):
        run_alpha_miner(EventLog())


def test_none_log_raises_clear_error():
    with pytest.raises(DiscoveryError):
        run_alpha_miner(None)