"""Unit test CSV exporter (summary dan case & evidence)."""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import pytest

from src.data_loader import load_xes
from src.exporter import (
    CASE_EVIDENCE_COLUMNS,
    DEFAULT_EVIDENCE_FILENAME,
    DEFAULT_SUMMARY_FILENAME,
    ExportError,
    SUMMARY_COLUMNS,
    build_case_evidence_rows,
    build_summary_rows,
    export_case_evidence_csv,
    export_event_log_xes,
    export_results,
    export_summary_csv,
)


def make_result(
    exercise_code: str = "11.22",
    summary: dict | None = None,
    case_ids: list[str] | None = None,
    evidence: list[dict] | None = None,
    per_case: list[dict] | None = None,
) -> dict:
    """Membentuk AnalysisResult minimal untuk pengujian ekspor."""
    return {
        "exercise_code": exercise_code,
        "rule_description": f"Aturan {exercise_code}",
        "summary": summary if summary is not None else {
            "case_count": 1,
            "total_cases": 4,
            "denominator": 4,
            "percentage": 25.0,
        },
        "case_ids": case_ids if case_ids is not None else ["C1"],
        "evidence": evidence if evidence is not None else [
            {"case_id": "C1", "pair_id": 1, "role": "cancelled", "event_index": 1},
            {"case_id": "C1", "pair_id": 1, "role": "accepted", "event_index": 2},
        ],
        "per_case": per_case if per_case is not None else [
            {"case_id": "C1", "pair_count": 1}
        ],
    }


def read_csv(path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False, dtype=str)


# ---------------------------------------------------------------------------
# Summary CSV
# ---------------------------------------------------------------------------
def test_summary_rows_cover_all_exercises(tmp_path):
    results = [
        make_result("11.7A", summary={
            "case_count": 2, "total_cases": 2, "denominator": 2,
            "percentage": 100.0, "mean_cycle_time_days": 3.5,
        }),
        make_result("11.15", summary={
            "case_count": 1, "total_cases": 10, "percentage": 10.0,
        }),
        make_result("11.22"),
    ]

    path = export_summary_csv(results, tmp_path / DEFAULT_SUMMARY_FILENAME)
    frame = read_csv(path)

    assert list(frame.columns) == SUMMARY_COLUMNS
    assert len(frame) == 3
    assert frame.loc[0, "mean_cycle_time_days"] == "3.5"
    # 11.15 tidak punya mean_cycle_time_days -> kosong
    assert frame.loc[1, "mean_cycle_time_days"] == ""
    # 11.15 tidak punya denominator eksplisit -> fallback total_cases
    assert frame.loc[1, "denominator"] == "10"
    assert frame.loc[2, "denominator"] == "4"
    assert frame.loc[2, "percentage"] == "25.0"


def test_summary_does_not_compute_percentage(tmp_path):
    results = [make_result("11.22", summary={"case_count": 1, "total_cases": 4})]
    frame = read_csv(export_summary_csv(results, tmp_path / "s.csv"))
    assert frame.loc[0, "percentage"] == ""


# ---------------------------------------------------------------------------
# Case & evidence CSV
# ---------------------------------------------------------------------------
def test_case_evidence_one_row_per_case_and_json_roundtrip(tmp_path):
    evidence = [
        {"case_id": "C1", "pair_id": 1, "role": "cancelled", "event_index": 1},
        {"case_id": "C1", "pair_id": 1, "role": "accepted", "event_index": 2},
        {"case_id": "C1", "pair_id": 2, "role": "cancelled", "event_index": 3},
        {"case_id": "C1", "pair_id": 2, "role": "accepted", "event_index": 5},
        {"case_id": "C2", "pair_id": 1, "role": "cancelled", "event_index": 1},
        {"case_id": "C2", "pair_id": 1, "role": "accepted", "event_index": 2},
    ]
    per_case = [
        {"case_id": "C1", "pair_count": 2},
        {"case_id": "C2", "pair_count": 1},
    ]
    result = make_result(case_ids=["C1", "C2"], evidence=evidence, per_case=per_case)

    path = export_case_evidence_csv(result, tmp_path / DEFAULT_EVIDENCE_FILENAME)
    frame = read_csv(path)

    assert list(frame.columns) == CASE_EVIDENCE_COLUMNS
    assert len(frame) == 2

    row_c1 = frame[frame["case_id"] == "C1"].iloc[0]
    parsed = json.loads(row_c1["evidence"])
    assert parsed == evidence[:4]
    assert [item["pair_id"] for item in parsed] == [1, 1, 2, 2]
    assert json.loads(row_c1["per_case_details"]) == per_case[0]

    row_c2 = frame[frame["case_id"] == "C2"].iloc[0]
    assert json.loads(row_c2["evidence"]) == evidence[4:]


def test_case_evidence_keeps_evidence_without_per_case(tmp_path):
    evidence = [{"case_id": "ONLY_EVIDENCE", "pair_id": 1, "role": "cancelled"}]
    result = make_result(case_ids=["ONLY_EVIDENCE"], evidence=evidence, per_case=[])

    frame = read_csv(export_case_evidence_csv(result, tmp_path / "e.csv"))
    assert len(frame) == 1
    assert frame.loc[0, "case_id"] == "ONLY_EVIDENCE"
    assert json.loads(frame.loc[0, "evidence"]) == evidence


# ---------------------------------------------------------------------------
# Encoding & pembuatan folder
# ---------------------------------------------------------------------------
def test_csv_uses_utf8_sig_bom(tmp_path):
    path = export_summary_csv([make_result()], tmp_path / "bom.csv")
    assert path.read_bytes()[:3] == b"\xef\xbb\xbf"


def test_nested_output_directory_is_created(tmp_path):
    target = tmp_path / "a" / "b" / "c" / "summary.csv"
    path = export_summary_csv([make_result()], target)
    assert path.is_file()


# ---------------------------------------------------------------------------
# Normalisasi input
# ---------------------------------------------------------------------------
def test_input_forms_produce_same_rows():
    result = make_result()
    single = build_summary_rows(result)
    listed = build_summary_rows([result])
    keyed = build_summary_rows({"11.22": result})

    assert single == listed == keyed


def test_export_results_returns_both_paths(tmp_path):
    paths = export_results({"11.22": make_result()}, tmp_path)
    assert set(paths) == {"summary", "case_evidence"}
    assert paths["summary"].name == DEFAULT_SUMMARY_FILENAME
    assert paths["case_evidence"].name == DEFAULT_EVIDENCE_FILENAME
    assert paths["summary"].is_file() and paths["case_evidence"].is_file()


# ---------------------------------------------------------------------------
# Nilai khusus
# ---------------------------------------------------------------------------
def test_none_nan_and_datetime_are_handled(tmp_path):
    evidence = [{
        "case_id": "C1",
        "pair_id": 1,
        "role": "cancelled",
        "org:resource": None,
        "time:timestamp": datetime(2017, 1, 1, 8, 0),
        "extra": float("nan"),
        "tags": ("a", "b"),
        "meta": {"n": float("nan")},
    }]
    result = make_result(evidence=evidence, per_case=[{"case_id": "C1", "note": None}])

    frame = read_csv(export_case_evidence_csv(result, tmp_path / "special.csv"))
    payload = json.loads(frame.loc[0, "evidence"])[0]

    assert payload["org:resource"] is None
    assert payload["time:timestamp"] == "2017-01-01T08:00:00"
    assert payload["extra"] is None
    assert payload["tags"] == ["a", "b"]
    assert payload["meta"]["n"] is None
    assert "nan" not in frame.loc[0, "evidence"].lower()


def test_numpy_scalars_keep_native_type(tmp_path):
    import numpy as np

    evidence = [{
        "case_id": "C1",
        "pair_id": 1,
        "role": "cancelled",
        "event_index": np.int64(3),
        "score": np.float64(1.5),
        "flag": np.bool_(True),
        "missing": np.float64("nan"),
    }]
    result = make_result(evidence=evidence, per_case=[{"case_id": "C1"}])

    frame = read_csv(export_case_evidence_csv(result, tmp_path / "numpy.csv"))
    payload = json.loads(frame.loc[0, "evidence"])[0]

    assert payload["event_index"] == 3 and isinstance(payload["event_index"], int)
    assert payload["score"] == 1.5 and isinstance(payload["score"], float)
    assert payload["flag"] is True
    assert payload["missing"] is None


def test_na_values_are_written_as_empty(tmp_path):
    import numpy as np
    import pandas as pd

    results = [make_result("11.15", summary={
        "case_count": 1,
        "total_cases": 4,
        "percentage": float("nan"),
        "mean_cycle_time_days": pd.NA,
        "denominator": np.nan,
    })]

    frame = read_csv(export_summary_csv(results, tmp_path / "na.csv"))
    assert frame.loc[0, "percentage"] == ""
    assert frame.loc[0, "mean_cycle_time_days"] == ""
    # denominator NaN jatuh ke fallback total_cases (perilaku yang disengaja).
    assert frame.loc[0, "denominator"] == "4"

    without_total = [make_result("11.15", summary={
        "case_count": 1,
        "percentage": 10.0,
        "denominator": float("nan"),
    })]
    frame = read_csv(export_summary_csv(without_total, tmp_path / "na2.csv"))
    assert frame.loc[0, "denominator"] == ""


def test_empty_results_write_header_only(tmp_path):
    summary = export_summary_csv([], tmp_path / "empty_summary.csv")
    evidence = export_case_evidence_csv([], tmp_path / "empty_evidence.csv")

    assert read_csv(summary).empty
    assert list(read_csv(summary).columns) == SUMMARY_COLUMNS
    assert read_csv(evidence).empty
    assert list(read_csv(evidence).columns) == CASE_EVIDENCE_COLUMNS


def test_build_case_evidence_rows_matches_written_csv(tmp_path):
    result = make_result()
    rows = build_case_evidence_rows(result)

    assert len(rows) == 1
    assert set(rows[0]) == set(CASE_EVIDENCE_COLUMNS)

    path = export_case_evidence_csv(result, tmp_path / "built.csv")
    frame = read_csv(path)
    assert json.loads(frame.loc[0, "evidence"]) == json.loads(rows[0]["evidence"])


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------
def test_invalid_result_raises_value_error(tmp_path):
    with pytest.raises(ValueError, match="tidak lengkap"):
        export_summary_csv({"exercise_code": "11.22"}, tmp_path / "x.csv")

    with pytest.raises(ValueError):
        build_summary_rows("bukan hasil analisis")


def test_unwritable_path_raises_export_error(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(ExportError, match="Gagal menulis"):
        export_summary_csv([make_result()], blocker / "summary.csv")


# ---------------------------------------------------------------------------
# Tidak memutasi hasil asli
# ---------------------------------------------------------------------------
def test_export_does_not_mutate_results(tmp_path):
    result = make_result()
    before = json.loads(json.dumps(result, default=str))
    export_results(result, tmp_path)
    after = json.loads(json.dumps(result, default=str))
    assert after == before


# ---------------------------------------------------------------------------
# Ekspor Sublog XES
# ---------------------------------------------------------------------------
def test_export_event_log_xes_roundtrip_and_errors(tmp_path):
    from datetime import timedelta, timezone
    from pm4py.objects.log.obj import Event, EventLog, Trace

    tz_plus1 = timezone(timedelta(hours=1))
    log = EventLog()
    tr = Trace(attributes={"concept:name": "CASE_X1", "AMOUNT_REQ": "15000"})
    tr.append(
        Event(
            {
                "concept:name": "A_SUBMITTED",
                "lifecycle:transition": "COMPLETE",
                "time:timestamp": datetime(2011, 11, 1, 0, 20, 0, tzinfo=tz_plus1),
            }
        )
    )
    log.append(tr)

    # Tanpa ekstensi .xes -> otomatis ditambahkan .xes
    written = export_event_log_xes(log, tmp_path / "sub" / "BPIC2012_A")
    assert written.name == "BPIC2012_A.xes"
    assert written.is_file()

    reloaded = load_xes(written)
    assert reloaded["total_cases"] == 1
    assert reloaded["total_events"] == 1
    assert reloaded["event_log"][0].attributes["AMOUNT_REQ"] == "15000"
    assert reloaded["event_log"][0][0]["time:timestamp"].isoformat().endswith("+01:00")

    with pytest.raises(ValueError):
        export_event_log_xes(None, tmp_path / "none.xes")

    with pytest.raises(ValueError):
        export_event_log_xes(EventLog(), tmp_path / "empty.xes")
