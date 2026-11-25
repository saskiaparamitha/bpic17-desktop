"""
Unit test mandiri Exercise 11.7 (A-E) menggunakan event log XES sintetis.

Mencakup skenario normal dan edge cases wajib sesuai instruksi proyek:
1. O_Accepted muncul 2x dalam 1 case -> dihitung 1 case (bukan 2), bukti 2 event.
2. Durasi (cycle time) dihitung dari trace utuh tanpa memotong event non-filter.
3. O_Refused + O_Accepted dalam 1 case -> lolos 11.7 C dan 11.7 D (tidak saling eksklusif).
4. O_Cancelled di tengah trace vs sebagai event paling akhir (endpoint) pada 11.7 E.
5. Trace dengan 1 event tunggal -> durasi 0.0 hari tanpa error.
6. Penanganan urutan event pada timestamp identik (tie-breaking urutan XES) & kronologis.
7. Hasil filter kosong (0 case lolos) -> mean_cycle_time_days == 0.0 tanpa ZeroDivisionError.
8. Konsistensi kontrak AnalysisResult & kesamaan 11.7 B dengan overview.py.
"""

from pathlib import Path
import sys
from xml.sax.saxutils import escape

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.analysis_117 import (
    analyze_117_a,
    analyze_117_b,
    analyze_117_c,
    analyze_117_d,
    analyze_117_e,
    run_all_117,
)
from src.data_loader import load_xes
from src.overview import generate_overview


def write_synthetic_xes(file_path, traces):
    """Membuat berkas XES sintetis sementara untuk pengujian unit."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<log xes.version="1.0" xes.features="nested-attributes" '
        'xmlns="http://www.xes-standard.org/">',
    ]

    for trace_data in traces:
        lines.append("  <trace>")
        case_id = trace_data.get("case_id")
        if case_id is not None:
            lines.append(
                f'    <string key="concept:name" value="{escape(str(case_id))}"/>'
            )

        for ev in trace_data.get("events", []):
            lines.append("    <event>")
            if ev.get("activity") is not None:
                lines.append(
                    f'      <string key="concept:name" '
                    f'value="{escape(str(ev["activity"]))}"/>'
                )
            if ev.get("timestamp") is not None:
                lines.append(
                    f'      <date key="time:timestamp" '
                    f'value="{escape(str(ev["timestamp"]))}"/>'
                )
            if ev.get("lifecycle") is not None:
                lines.append(
                    f'      <string key="lifecycle:transition" '
                    f'value="{escape(str(ev["lifecycle"]))}"/>'
                )
            if ev.get("resource") is not None:
                lines.append(
                    f'      <string key="org:resource" '
                    f'value="{escape(str(ev["resource"]))}"/>'
                )
            lines.append("    </event>")

        lines.append("  </trace>")

    lines.append("</log>")
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path


# =========================================================================
# TEST 1: 11.7 A & 11.7 B (TOTAL CASE UNIK, CYCLE TIME, & TRACE 1 EVENT)
# =========================================================================
def test_117_a_and_b_with_single_event_trace_and_overview_parity(tmp_path):
    traces = [
        {
            # Durasi: 4.0 hari (1 Jan 00:00 -> 5 Jan 00:00)
            "case_id": "CASE_MULTI",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-01-01T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-01-03T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
                {
                    "activity": "W_Validate application",
                    "timestamp": "2017-01-05T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
            ],
        },
        {
            # Trace 1 event tunggal -> durasi 0.0 hari
            "case_id": "CASE_SINGLE",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-02-01T12:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_1",
                }
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "ab_test.xes", traces)
    event_log = load_xes(xes_file)["event_log"]
    overview = generate_overview(event_log)

    res_a = analyze_117_a(event_log)
    res_b = analyze_117_b(event_log)

    assert res_a["exercise_code"] == "11.7A"
    assert res_a["summary"]["case_count"] == 2
    assert res_a["case_ids"] == ["CASE_MULTI", "CASE_SINGLE"]

    # Rata-rata cycle time = (4.0 + 0.0) / 2 = 2.0 hari, sama persis dgn overview.py
    assert res_b["exercise_code"] == "11.7B"
    assert res_b["summary"]["case_count"] == 2
    assert res_b["summary"]["mean_cycle_time_days"] == pytest.approx(2.0)
    assert res_b["summary"]["mean_cycle_time_days"] == pytest.approx(
        overview["mean_cycle_time_days"]
    )

    single_case_info = next(
        item for item in res_b["per_case"] if item["case_id"] == "CASE_SINGLE"
    )
    assert single_case_info["cycle_time_days"] == pytest.approx(0.0)


# =========================================================================
# TEST 2: 11.7 C (2x O_ACCEPTED -> 1 CASE, DURASI DARI TRACE UTUH)
# =========================================================================
def test_117_c_duplicate_accepted_counted_once_and_full_trace_duration(tmp_path):
    traces = [
        {
            # Trace utuh: 1 Jan -> 11 Jan = 10.0 hari.
            # O_Accepted muncul 2x pada 3 Jan dan 5 Jan (selisih antar O_Accepted = 2 hari).
            # Durasi case WAJIB tetap 10.0 hari (tidak boleh memotong event non-O_Accepted).
            "case_id": "CASE_DOUBLE_ACC",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-01-01T08:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-01-03T08:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-01-05T08:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_3",
                },
                {
                    "activity": "W_Validate application",
                    "timestamp": "2017-01-11T08:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_4",
                },
            ],
        },
        {
            "case_id": "CASE_NO_ACC",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-01-01T00:00:00.000+00:00",
                },
                {
                    "activity": "A_Denied",
                    "timestamp": "2017-01-02T00:00:00.000+00:00",
                },
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "c_double.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    res_c = analyze_117_c(event_log)

    assert res_c["exercise_code"] == "11.7C"
    assert res_c["summary"]["case_count"] == 1
    assert res_c["summary"]["total_cases"] == 2
    assert res_c["case_ids"] == ["CASE_DOUBLE_ACC"]
    assert len(res_c["evidence"]) == 2
    assert all(ev["concept:name"] == "O_Accepted" for ev in res_c["evidence"])
    assert res_c["summary"]["mean_cycle_time_days"] == pytest.approx(10.0)
    assert res_c["per_case"][0]["cycle_time_days"] == pytest.approx(10.0)


# =========================================================================
# TEST 3: 11.7 C & 11.7 D TUMPANG TINDIH (NON-EXCLUSIVE CONTAINS)
# =========================================================================
def test_117_c_and_d_overlap_non_exclusive(tmp_path):
    traces = [
        {
            # Memiliki O_Refused sekaligus O_Accepted -> lolos 11.7 C dan 11.7 D (durasi 6 hari)
            "case_id": "CASE_BOTH",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-03-01T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Refused",
                    "timestamp": "2017-03-03T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-03-07T00:00:00.000+00:00",
                },
            ],
        },
        {
            # Hanya O_Refused -> lolos 11.7 D saja (durasi 2 hari)
            "case_id": "CASE_ONLY_REFUSED",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-03-10T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Refused",
                    "timestamp": "2017-03-12T00:00:00.000+00:00",
                },
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "cd_overlap.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    res_c = analyze_117_c(event_log)
    res_d = analyze_117_d(event_log)

    assert res_c["case_ids"] == ["CASE_BOTH"]
    assert res_c["summary"]["case_count"] == 1
    assert res_c["summary"]["mean_cycle_time_days"] == pytest.approx(6.0)

    assert res_d["case_ids"] == ["CASE_BOTH", "CASE_ONLY_REFUSED"]
    assert res_d["summary"]["case_count"] == 2
    # Mean cycle time D = (6.0 + 2.0) / 2 = 4.0 hari
    assert res_d["summary"]["mean_cycle_time_days"] == pytest.approx(4.0)


# =========================================================================
# TEST 4: 11.7 E (O_CANCELLED DI TENGAH VS DI AKHIR TRACE)
# =========================================================================
def test_117_e_cancelled_middle_vs_endpoint(tmp_path):
    traces = [
        {
            # O_Cancelled di tengah lalu masih lanjut ke O_Accepted -> TIDAK lolos 11.7 E
            "case_id": "CASE_CANCEL_MIDDLE",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-04-01T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-04-03T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-04-06T00:00:00.000+00:00",
                },
            ],
        },
        {
            # Event paling akhir adalah O_Cancelled -> LOLOS 11.7 E (durasi 8.0 hari)
            "case_id": "CASE_CANCEL_END",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-04-01T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-04-04T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-04-09T00:00:00.000+00:00",
                },
            ],
        },
        {
            # Trace 1 event tunggal berupa O_Cancelled -> LOLOS 11.7 E (durasi 0.0 hari)
            "case_id": "CASE_CANCEL_SINGLE",
            "events": [
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-04-15T10:00:00.000+00:00",
                }
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "e_endpoint.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    res_e = analyze_117_e(event_log)

    assert res_e["exercise_code"] == "11.7E"
    assert res_e["summary"]["case_count"] == 2
    assert res_e["case_ids"] == ["CASE_CANCEL_END", "CASE_CANCEL_SINGLE"]
    # Mean cycle time = (8.0 + 0.0) / 2 = 4.0 hari
    assert res_e["summary"]["mean_cycle_time_days"] == pytest.approx(4.0)
    assert len(res_e["evidence"]) == 2
    assert all(ev["concept:name"] == "O_Cancelled" for ev in res_e["evidence"])


# =========================================================================
# TEST 5: TIE-BREAKING TIMESTAMP IDENTIK & PENGURUTAN KRONOLOGIS
# =========================================================================
def test_117_e_identical_timestamp_and_chronological_order(tmp_path):
    traces = [
        {
            # Dua event terakhir memiliki timestamp sama persis;
            # O_Cancelled berada paling akhir pada urutan XML -> LOLOS 11.7 E
            "case_id": "CASE_TIE_ENDS_CANCELLED",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-05-01T00:00:00.000+00:00",
                },
                {
                    "activity": "A_Cancelled",
                    "timestamp": "2017-05-03T12:00:00.000+00:00",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-05-03T12:00:00.000+00:00",
                },
            ],
        },
        {
            # Dua event terakhir memiliki timestamp sama persis;
            # namun event setelah O_Cancelled di XML adalah W_Call after offers -> TIDAK LOLOS
            "case_id": "CASE_TIE_ENDS_OTHER",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-05-01T00:00:00.000+00:00",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-05-03T12:00:00.000+00:00",
                },
                {
                    "activity": "W_Call after offers",
                    "timestamp": "2017-05-03T12:00:00.000+00:00",
                },
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "tie_break.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    res_e = analyze_117_e(event_log)
    assert res_e["case_ids"] == ["CASE_TIE_ENDS_CANCELLED"]
    assert res_e["summary"]["case_count"] == 1


# =========================================================================
# TEST 6: FILTER KOSONG (0 CASE LOLOS) & DUPLICATE CASE ID GUARD
# =========================================================================
def test_117_empty_matches_and_duplicate_case_id_guard(tmp_path):
    traces = [
        {
            "case_id": "DUP_CASE_01",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-06-01T00:00:00.000+00:00",
                },
                {
                    "activity": "A_Submitted",
                    "timestamp": "2017-06-02T00:00:00.000+00:00",
                },
            ],
        },
        {
            # Case ID duplikat tidak boleh dihitung 2 kali pada level case
            "case_id": "DUP_CASE_01",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-06-01T00:00:00.000+00:00",
                }
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "empty_filter.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    all_res = run_all_117(event_log)

    assert all_res["11.7A"]["summary"]["case_count"] == 1
    for code in ("11.7C", "11.7D", "11.7E"):
        assert all_res[code]["summary"]["case_count"] == 0
        assert all_res[code]["case_ids"] == []
        assert all_res[code]["evidence"] == []
        assert all_res[code]["per_case"] == []
        assert all_res[code]["summary"]["mean_cycle_time_days"] == 0.0


# =========================================================================
# TEST 7: KONSISTENSI KONTRAK ANALYSISRESULT PADA RUN_ALL_117
# =========================================================================
def test_run_all_117_matches_individual_functions_and_contracts(tmp_path):
    traces = [
        {
            "case_id": "C1",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-01-01T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
                {
                    "activity": "O_Accepted",
                    "timestamp": "2017-01-04T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
            ],
        },
        {
            "case_id": "C2",
            "events": [
                {
                    "activity": "A_Create Application",
                    "timestamp": "2017-01-01T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
                {
                    "activity": "O_Cancelled",
                    "timestamp": "2017-01-06T00:00:00.000+00:00",
                    "lifecycle": "complete",
                    "resource": "User_3",
                },
            ],
        },
    ]

    xes_file = write_synthetic_xes(tmp_path / "contract_check.xes", traces)
    event_log = load_xes(xes_file)["event_log"]

    batch = run_all_117(event_log)
    individual = {
        "11.7A": analyze_117_a(event_log),
        "11.7B": analyze_117_b(event_log),
        "11.7C": analyze_117_c(event_log),
        "11.7D": analyze_117_d(event_log),
        "11.7E": analyze_117_e(event_log),
    }

    expected_keys = {
        "exercise_code",
        "rule_description",
        "summary",
        "case_ids",
        "evidence",
        "per_case",
    }

    for code, res in batch.items():
        assert set(res.keys()) == expected_keys
        assert res == individual[code]
        assert len(res["case_ids"]) == res["summary"]["case_count"]
        assert len(res["per_case"]) == res["summary"]["case_count"]
