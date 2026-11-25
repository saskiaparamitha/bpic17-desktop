"""
Integration test alur end-to-end modul Anggota 1-4.

Alur: XES sintetis -> loader -> overview -> analisis 11.7, 11.15, 11.18,
11.22 -> ekspor dua CSV -> baca kembali dan validasi isi.
"""

from __future__ import annotations

import json

import pandas as pd

from helpers import event, write_xes
from src.analysis_1122 import analyze_1122
from src.analysis_115_118 import run_all_115_118
from src.analysis_117 import run_all_117
from src.data_loader import load_xes
from src.exporter import (
    CASE_EVIDENCE_COLUMNS,
    DEFAULT_EVIDENCE_FILENAME,
    DEFAULT_SUMMARY_FILENAME,
    SUMMARY_COLUMNS,
    export_results,
)
from src.overview import generate_overview

FRAUD = "W_Assess Potential Fraud"


def build_traces() -> list[dict]:
    """Dataset sintetis kecil yang menyentuh seluruh aturan analisis."""
    return [
        {
            # Lolos 11.7C, 11.15, 11.18, dan 11.22.
            "case_id": "APP_MATCH",
            "events": [
                event("A_Create Application", "2017-01-01T00:00:00.000+00:00", resource="U1"),
                event(FRAUD, "2017-01-02T00:00:00.000+00:00", resource="U1"),
                event("O_Cancelled", "2017-01-03T00:00:00.000+00:00", resource="U2"),
                event("W_Call after offers", "2017-01-04T00:00:00.000+00:00", resource="U3"),
                event(FRAUD, "2017-01-05T00:00:00.000+00:00", resource="U1"),
                event("O_Accepted", "2017-01-06T00:00:00.000+00:00", resource="U2"),
            ],
        },
        {
            # Lolos 11.7D (O_Refused) dan berakhir dengan O_Cancelled untuk 11.7E.
            "case_id": "APP_REFUSED",
            "events": [
                event("A_Create Application", "2017-02-01T00:00:00.000+00:00", resource="U4"),
                event("O_Refused", "2017-02-02T00:00:00.000+00:00", resource="U5"),
                event("O_Cancelled", "2017-02-03T00:00:00.000+00:00", resource="U5"),
            ],
        },
        {
            # Tidak menyentuh aturan mana pun selain total case.
            "case_id": "APP_PLAIN",
            "events": [
                event("A_Create Application", "2017-03-01T00:00:00.000+00:00", resource="U6"),
                event("W_Validate application", "2017-03-02T00:00:00.000+00:00", resource="U6"),
            ],
        },
        {
            # O_Accepted sebelum O_Cancelled -> lolos 11.7C tetapi TIDAK 11.22.
            "case_id": "APP_ACCEPT_FIRST",
            "events": [
                event("A_Create Application", "2017-04-01T00:00:00.000+00:00", resource="U7"),
                event("O_Accepted", "2017-04-02T00:00:00.000+00:00", resource="U7"),
                event("O_Cancelled", "2017-04-03T00:00:00.000+00:00", resource="U8"),
            ],
        },
    ]


def read_csv(path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False, dtype=str)


def test_full_pipeline_from_xes_to_csv(tmp_path):
    # 1-2. Buat XES sintetis dan muat melalui loader.
    xes_path = write_xes(tmp_path, build_traces(), "integration.xes")
    loaded = load_xes(xes_path)
    log = loaded["event_log"]

    assert loaded["total_cases"] == 4
    assert loaded["total_events"] == 6 + 3 + 2 + 3

    # 3. Overview.
    overview = generate_overview(log)
    assert overview["total_cases"] == loaded["total_cases"]
    assert overview["total_events"] == loaded["total_events"]
    assert overview["mean_cycle_time_days"] is not None

    # 4. Exercise 11.7 A-E.
    results_117 = run_all_117(log)
    assert set(results_117) == {"11.7A", "11.7B", "11.7C", "11.7D", "11.7E"}
    assert results_117["11.7A"]["summary"]["case_count"] == 4
    assert results_117["11.7C"]["case_ids"] == ["APP_MATCH", "APP_ACCEPT_FIRST"]
    assert results_117["11.7D"]["case_ids"] == ["APP_REFUSED"]
    # Endpoint filter: APP_REFUSED dan APP_ACCEPT_FIRST sama-sama diakhiri O_Cancelled.
    assert results_117["11.7E"]["case_ids"] == ["APP_REFUSED", "APP_ACCEPT_FIRST"]

    # 5. Exercise 11.15 dan 11.18.
    results_115_118 = run_all_115_118(log)
    assert results_115_118["11.15"]["case_ids"] == ["APP_MATCH"]
    assert results_115_118["11.18"]["case_ids"] == ["APP_MATCH"]

    # 6. Exercise 11.22.
    result_1122 = analyze_1122(log)
    assert result_1122["case_ids"] == ["APP_MATCH"]

    # 7. Gabungkan seluruh AnalysisResult.
    combined = {**results_117, **results_115_118, "11.22": result_1122}
    assert len(combined) == 8

    # 8. Ekspor kedua CSV.
    paths = export_results(combined, tmp_path)
    assert paths["summary"].name == DEFAULT_SUMMARY_FILENAME
    assert paths["case_evidence"].name == DEFAULT_EVIDENCE_FILENAME

    # 9. Baca kembali dan validasi struktur.
    summary_frame = read_csv(paths["summary"])
    evidence_frame = read_csv(paths["case_evidence"])

    assert list(summary_frame.columns) == SUMMARY_COLUMNS
    assert len(summary_frame) == len(combined)
    assert set(summary_frame["exercise_code"]) == set(combined)

    expected_rows = sum(len(result["case_ids"]) for result in combined.values())
    assert len(evidence_frame) == expected_rows
    assert list(evidence_frame.columns) == CASE_EVIDENCE_COLUMNS

    # 10. Validasi silang isi.
    for code, result in combined.items():
        row = summary_frame[summary_frame["exercise_code"] == code].iloc[0]
        assert int(row["case_count"]) == len(result["case_ids"])
        assert int(row["denominator"]) == result["summary"]["total_cases"]

    match_rows = evidence_frame[
        (evidence_frame["exercise_code"] == "11.22")
        & (evidence_frame["case_id"] == "APP_MATCH")
    ]
    assert len(match_rows) == 1
    parsed = json.loads(match_rows.iloc[0]["evidence"])
    assert len(parsed) == 2
    assert {item["role"] for item in parsed} == {"cancelled", "accepted"}


def test_integration_artifacts_stay_in_tmp(tmp_path):
    xes_path = write_xes(tmp_path, build_traces(), "only_tmp.xes")
    loaded = load_xes(xes_path)
    export_results([analyze_1122(loaded["event_log"])], tmp_path)

    assert {path.name for path in tmp_path.iterdir()} == {
        "only_tmp.xes",
        DEFAULT_SUMMARY_FILENAME,
        DEFAULT_EVIDENCE_FILENAME,
    }
