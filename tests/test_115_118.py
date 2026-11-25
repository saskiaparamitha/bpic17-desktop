from pathlib import Path
import sys
from xml.sax.saxutils import escape

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.analysis_115_118 import analyze_115, analyze_118, run_all_115_118
from src.data_loader import load_xes

ACT = "W_Assess Potential Fraud"


def write_xes(path, traces):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<log xes.version="1.0" xmlns="http://www.xes-standard.org/">',
    ]
    for t in traces:
        lines.append("<trace>")
        lines.append(f'<string key="concept:name" value="{escape(t["case_id"])}"/>')
        for ev in t["events"]:
            lines.append("<event>")
            lines.append(f'<string key="concept:name" value="{escape(ev["activity"])}"/>')
            lines.append(f'<date key="time:timestamp" value="{ev["timestamp"]}"/>')
            if ev.get("lifecycle") is not None:
                lines.append(f'<string key="lifecycle:transition" value="{ev["lifecycle"]}"/>')
            if ev.get("resource") is not None:
                lines.append(f'<string key="org:resource" value="{escape(ev["resource"])}"/>')
            lines.append("</event>")
        lines.append("</trace>")
    lines.append("</log>")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def ev(activity, ts, lifecycle="complete", resource="User_1"):
    return {"activity": activity, "timestamp": ts, "lifecycle": lifecycle, "resource": resource}


def run(tmp_path, traces):
    return analyze_115(load_xes(write_xes(tmp_path / "t.xes", traces))["event_log"])


def test_schedule_twice_complete_once_fails(tmp_path):
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "schedule"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "schedule"),
        ev(ACT, "2017-01-03T00:00:00.000+00:00", "complete"),
    ]}])
    assert res["summary"]["case_count"] == 0
    assert res["case_ids"] == [] and res["evidence"] == [] and res["per_case"] == []


def test_two_complete_passes_and_evidence_only_complete(tmp_path):
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "schedule"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "start"),
        ev(ACT, "2017-01-03T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-04T00:00:00.000+00:00", "abort", "U1"),
        ev(ACT, "2017-01-05T00:00:00.000+00:00", "complete", "U2"),
    ]}])
    assert res["case_ids"] == ["C1"]
    assert len(res["evidence"]) == 2
    assert all(e["lifecycle:transition"] == "complete" for e in res["evidence"])
    assert res["per_case"][0]["complete_count"] == 2


def test_case_counted_once_with_three_complete(tmp_path):
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, f"2017-01-0{i}T00:00:00.000+00:00") for i in (1, 2, 3)
    ]}])
    assert res["summary"]["case_count"] == 1
    assert len(res["evidence"]) == 3
    assert res["per_case"][0]["complete_count"] == 3


def test_other_activity_and_missing_lifecycle_ignored(tmp_path):
    res = run(tmp_path, [
        {"case_id": "C1", "events": [
            ev("W_Validate application", "2017-01-01T00:00:00.000+00:00"),
            ev("W_Validate application", "2017-01-02T00:00:00.000+00:00"),
        ]},
        {"case_id": "C2", "events": [
            ev(ACT, "2017-01-01T00:00:00.000+00:00", None),
            ev(ACT, "2017-01-02T00:00:00.000+00:00", None),
        ]},
    ])
    assert res["summary"]["case_count"] == 0
    assert res["summary"]["total_cases"] == 2
    assert res["summary"]["percentage"] == 0.0


def test_identical_timestamp_keeps_xes_order(tmp_path):
    ts = "2017-01-01T00:00:00.000+00:00"
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, ts, "complete", "First"),
        ev(ACT, ts, "complete", "Second"),
    ]}])
    assert [e["org:resource"] for e in res["evidence"]] == ["First", "Second"]


def test_duplicate_case_id_and_denominator(tmp_path):
    two = [ev(ACT, "2017-01-01T00:00:00.000+00:00"), ev(ACT, "2017-01-02T00:00:00.000+00:00")]
    res = run(tmp_path, [
        {"case_id": "D", "events": two},
        {"case_id": "D", "events": two},
        {"case_id": "E", "events": [ev("A_Create Application", "2017-01-01T00:00:00.000+00:00")]},
    ])
    assert res["case_ids"] == ["D"]
    assert res["summary"]["total_cases"] == 2
    assert res["summary"]["percentage"] == 50.0


def test_contract_keys(tmp_path):
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00"), ev(ACT, "2017-01-02T00:00:00.000+00:00")]}])
    assert set(res) == {"exercise_code", "rule_description", "summary",
                        "case_ids", "evidence", "per_case"}
    assert res["exercise_code"] == "11.15"
    assert len(res["case_ids"]) == res["summary"]["case_count"] == len(res["per_case"])

def test_activity_name_case_insensitive(tmp_path):
    res = run(tmp_path, [{"case_id": "C1", "events": [
        ev("W_Assess potential fraud", "2017-01-01T00:00:00.000+00:00"),
        ev("W_Assess potential fraud", "2017-01-02T00:00:00.000+00:00"),
    ]}])
    assert res["case_ids"] == ["C1"]

def run118(tmp_path, traces):
    return analyze_118(load_xes(write_xes(tmp_path / "t118.xes", traces))["event_log"])


def test_118_different_resources_pass_115_fail_118(tmp_path):
    traces = [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "complete", "U2"),
    ]}]
    assert analyze_115(load_xes(write_xes(tmp_path / "a.xes", traces))["event_log"])["case_ids"] == ["C1"]
    assert run118(tmp_path, traces)["case_ids"] == []


def test_118_same_resource_passes_both(tmp_path):
    traces = [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "complete", "U1"),
    ]}]
    res = run118(tmp_path, traces)
    assert res["case_ids"] == ["C1"]
    assert res["per_case"][0]["repeated_resources"] == {"U1": 2}
    assert len(res["evidence"]) == 2


def test_118_null_and_empty_resource_fail(tmp_path):
    for i, r in enumerate([None, "", "  ", "NaN", "None"]):
        traces = [{"case_id": "C1", "events": [
            ev(ACT, "2017-01-01T00:00:00.000+00:00", "complete", r),
            ev(ACT, "2017-01-02T00:00:00.000+00:00", "complete", r),
        ]}]
        res = analyze_118(load_xes(write_xes(tmp_path / f"n{i}.xes", traces))["event_log"])
        assert res["case_ids"] == [], r


def test_118_evidence_only_repeated_resource(tmp_path):
    res = run118(tmp_path, [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "complete", "U2"),
        ev(ACT, "2017-01-03T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-04T00:00:00.000+00:00", "schedule", "U2"),
        ev(ACT, "2017-01-05T00:00:00.000+00:00", "complete", None),
    ]}])
    assert res["case_ids"] == ["C1"]
    assert [e["org:resource"] for e in res["evidence"]] == ["U1", "U1"]
    assert all(e["lifecycle:transition"] == "complete" for e in res["evidence"])


def test_run_all_matches_individual(tmp_path):
    traces = [{"case_id": "C1", "events": [
        ev(ACT, "2017-01-01T00:00:00.000+00:00", "complete", "U1"),
        ev(ACT, "2017-01-02T00:00:00.000+00:00", "complete", "U1"),
    ]}]
    log = load_xes(write_xes(tmp_path / "r.xes", traces))["event_log"]
    both = run_all_115_118(log)
    assert both["11.15"] == analyze_115(log)
    assert both["11.18"] == analyze_118(log)
    assert set(both["11.18"]) == {"exercise_code", "rule_description", "summary",
                                  "case_ids", "evidence", "per_case"}