"""
Unit test untuk preprocessing konsisten (src/preprocessing.py),
mesin filter case-level ala Fluxicon Disco (src/disco_filters.py),
dan Process Map DFG (src/process_map.py).

Termasuk uji paritas matematis yang memastikan filter general-purpose menghasilkan
angka identik 100% dengan modul analisis Tahap 1 (11.7 C-E, 11.15, 11.18, 11.22).
"""

from __future__ import annotations

import pytest

from helpers import event, write_xes
from src.analysis_115_118 import run_all_115_118
from src.analysis_117 import run_all_117
from src.analysis_1122 import analyze_1122
from src.contracts import create_filter_rule
from src.data_loader import load_xes
from src.disco_filters import apply_filter_chain
from src.overview import extract_trace_variants, generate_overview
from src.preprocessing import ensure_graphviz_in_path, prepare_event_log
from src.process_map import build_disco_dfg_graph, compute_dfg_statistics

FRAUD = "W_Assess Potential Fraud"


def _comprehensive_traces() -> list[dict]:
    return [
        {
            # Durasi: 10 hari | Contains O_Accepted (2x), Rework FRAUD complete 2x (same res U1),
            # O_Cancelled eventually followed by O_Accepted (tidak berakhir O_Cancelled)
            "case_id": "CASE_A",
            "events": [
                event("A_Create Application", "2017-01-01T00:00:00+00:00", resource="U1"),
                event(FRAUD, "2017-01-02T00:00:00+00:00", lifecycle="complete", resource="U1"),
                event("O_Cancelled", "2017-01-03T00:00:00+00:00", resource="U2"),
                event("W_Call after offers", "2017-01-04T00:00:00+00:00", resource="U3"),
                event(FRAUD, "2017-01-05T00:00:00+00:00", lifecycle="complete", resource="U1"),
                event("O_Accepted", "2017-01-07T00:00:00+00:00", resource="U2"),
                event("O_Accepted", "2017-01-09T00:00:00+00:00", resource="U2"),
                event("W_Validate application", "2017-01-11T00:00:00+00:00", resource="U4"),
            ],
        },
        {
            # Durasi: 50 hari (slow case >= 45 hari) | Overlap O_Refused + O_Accepted,
            # Rework FRAUD complete 2x beda resource (U2 & U3) -> lolos 11.15, gagal 11.18
            "case_id": "CASE_B",
            "events": [
                event("A_Create Application", "2017-01-01T00:00:00+00:00", resource="U2"),
                event(FRAUD, "2017-01-05T00:00:00+00:00", lifecycle="complete", resource="U2"),
                event("O_Refused", "2017-01-10T00:00:00+00:00", resource="U3"),
                event(FRAUD, "2017-01-15T00:00:00+00:00", lifecycle="complete", resource="U3"),
                event("O_Accepted", "2017-02-20T00:00:00+00:00", resource="U3"),
            ],
        },
        {
            # Durasi: 4 hari | Berakhir O_Cancelled (lolos 11.7 E),
            # FRAUD 2x schedule + 1x complete -> gagal 11.15, resource None pada complete
            "case_id": "CASE_C",
            "events": [
                event("A_Create Application", "2017-03-01T00:00:00+00:00", resource="U5"),
                event(FRAUD, "2017-03-02T00:00:00+00:00", lifecycle="schedule", resource="U5"),
                event(FRAUD, "2017-03-02T01:00:00+00:00", lifecycle="schedule", resource="U5"),
                event(FRAUD, "2017-03-03T00:00:00+00:00", lifecycle="complete", resource=None),
                event("O_Refused", "2017-03-04T00:00:00+00:00", resource="U6"),
                event("O_Cancelled", "2017-03-05T00:00:00+00:00", resource="U6"),
            ],
        },
        {
            # Durasi: 2 hari | FRAUD 2x complete tanpa resource (kosong) -> lolos 11.15, GAGAL 11.18
            "case_id": "CASE_D",
            "events": [
                event("A_Create Application", "2017-04-01T00:00:00+00:00", resource="U7"),
                event(FRAUD, "2017-04-01T12:00:00+00:00", lifecycle="complete", resource=None),
                event(FRAUD, "2017-04-02T12:00:00+00:00", lifecycle="complete", resource=""),
                event("O_Cancelled", "2017-04-03T00:00:00+00:00", resource="U7"),
            ],
        },
    ]


def test_prepare_event_log_full_and_subset_consistency(tmp_path):
    xes_path = write_xes(tmp_path, _comprehensive_traces(), "prep.xes")
    loaded = load_xes(xes_path)

    full = prepare_event_log(loaded)
    assert full["is_subset"] is False
    assert full["subset_note"] is None
    assert full["total_cases"] == 4
    assert full["original_total_cases"] == 4
    assert full["activity_count"] >= 6

    sub = prepare_event_log(loaded, subset_case_limit=2)
    assert sub["is_subset"] is True
    assert "SUBSET AKTIF" in (sub["subset_note"] or "")
    assert sub["total_cases"] == 2
    assert sub["original_total_cases"] == 4
    assert [t.attributes["concept:name"] for t in sub["event_log"]] == ["CASE_A", "CASE_B"]

    with pytest.raises(ValueError):
        prepare_event_log(loaded, subset_case_limit=0)


def test_disco_filters_exact_parity_with_stage1_exercises(tmp_path):
    xes_path = write_xes(tmp_path, _comprehensive_traces(), "parity.xes")
    prepared = prepare_event_log(load_xes(xes_path))
    log = prepared["event_log"]

    ref_117 = run_all_117(log)
    ref_115_118 = run_all_115_118(log)
    ref_1122 = analyze_1122(log)

    # 1. Attribute Contains O_Accepted == 11.7 C (durasi tetap dari trace utuh!)
    f_log_c, res_c = apply_filter_chain(
        log,
        [create_filter_rule("attribute", "Contains O_Accepted", {"attribute": "concept:name", "values": ["O_Accepted"], "mode": "mandatory"})],
    )
    assert res_c["case_ids"] == ref_117["11.7C"]["case_ids"]
    assert res_c["summary"]["case_count"] == ref_117["11.7C"]["summary"]["case_count"]
    assert res_c["summary"]["mean_cycle_time_days"] == pytest.approx(
        ref_117["11.7C"]["summary"]["mean_cycle_time_days"]
    )
    # Pastikan trace CASE_A utuh (8 events, tidak dipotong menjadi 2 event O_Accepted saja)
    assert len(f_log_c[0]) == 8

    # 2. Attribute Contains O_Refused == 11.7 D
    _, res_d = apply_filter_chain(
        log,
        [create_filter_rule("attribute", "Contains O_Refused", {"attribute": "concept:name", "values": ["O_Refused"], "mode": "mandatory"})],
    )
    assert res_d["case_ids"] == ref_117["11.7D"]["case_ids"]
    assert res_d["summary"]["mean_cycle_time_days"] == pytest.approx(
        ref_117["11.7D"]["summary"]["mean_cycle_time_days"]
    )

    # 3. Endpoints Ends With O_Cancelled == 11.7 E
    _, res_e = apply_filter_chain(
        log,
        [create_filter_rule("endpoints", "Ends O_Cancelled", {"end_activities": ["O_Cancelled"], "mode": "keep"})],
    )
    assert res_e["case_ids"] == ref_117["11.7E"]["case_ids"]
    assert res_e["summary"]["case_count"] == 2  # CASE_C & CASE_D (CASE_A tidak masuk!)
    assert res_e["summary"]["mean_cycle_time_days"] == pytest.approx(
        ref_117["11.7E"]["summary"]["mean_cycle_time_days"]
    )

    # 4. Follower Rework complete >= 2 == 11.15
    _, res_115 = apply_filter_chain(
        log,
        [
            create_filter_rule(
                "follower",
                "Rework Fraud Complete",
                {
                    "first_activity": FRAUD,
                    "second_activity": FRAUD,
                    "relation": "eventually",
                    "lifecycle": "complete",
                    "min_occurrences": 2,
                    "resource_constraint": "any",
                },
            )
        ],
    )
    assert res_115["case_ids"] == ref_115_118["11.15"]["case_ids"]
    assert res_115["summary"]["case_count"] == 3  # CASE_A, CASE_B, CASE_D

    # 5. Follower Rework complete >= 2 Same Resource == 11.18 (tolak resource kosong!)
    _, res_118 = apply_filter_chain(
        log,
        [
            create_filter_rule(
                "follower",
                "Rework Fraud Same Resource",
                {
                    "first_activity": FRAUD,
                    "second_activity": FRAUD,
                    "relation": "eventually",
                    "lifecycle": "complete",
                    "min_occurrences": 2,
                    "resource_constraint": "same",
                },
            )
        ],
    )
    assert res_118["case_ids"] == ref_115_118["11.18"]["case_ids"]
    assert res_118["case_ids"] == ["CASE_A"]

    # 6. Follower Eventually Follows O_Cancelled -> O_Accepted == 11.22
    _, res_1122 = apply_filter_chain(
        log,
        [
            create_filter_rule(
                "follower",
                "O_Cancelled -> O_Accepted",
                {
                    "first_activity": "O_Cancelled",
                    "second_activity": "O_Accepted",
                    "relation": "eventually",
                },
            )
        ],
    )
    assert res_1122["case_ids"] == ref_1122["case_ids"]
    assert res_1122["summary"]["denominator"] == ref_1122["summary"]["denominator"]
    assert res_1122["summary"]["percentage"] == pytest.approx(
        ref_1122["summary"]["percentage"]
    )


def test_performance_timeframe_variation_and_chained_filters(tmp_path):
    xes_path = write_xes(tmp_path, _comprehensive_traces(), "chain.xes")
    log = prepare_event_log(load_xes(xes_path))["event_log"]

    # Performance filter (slow cases >= 45 hari)
    _, slow = apply_filter_chain(
        log,
        [create_filter_rule("performance", "Slow >= 45d", {"min_duration_days": 45.0})],
    )
    assert slow["case_ids"] == ["CASE_B"]

    # Timeframe filter (Maret 2017 saja)
    _, mar = apply_filter_chain(
        log,
        [
            create_filter_rule(
                "timeframe",
                "Maret 2017",
                {
                    "mode": "contained",
                    "start_time": "2017-03-01T00:00:00+00:00",
                    "end_time": "2017-03-31T23:59:59+00:00",
                },
            )
        ],
    )
    assert mar["case_ids"] == ["CASE_C"]

    # Variation filter (Top-2 variants & explicit Case ID)
    variants = extract_trace_variants(log)
    assert len(variants) == 4
    _, var_res = apply_filter_chain(
        log,
        [create_filter_rule("variation", "Specific Case", {"case_ids": ["CASE_A", "CASE_D"]})],
    )
    assert var_res["case_ids"] == ["CASE_A", "CASE_D"]

    # Filter Chain (AND): Contains O_Refused AND Ends With O_Cancelled -> hanya CASE_C
    _, chained = apply_filter_chain(
        log,
        [
            create_filter_rule(
                "attribute",
                "Contains O_Refused",
                {"attribute": "concept:name", "values": ["O_Refused"], "mode": "mandatory"},
            ),
            create_filter_rule(
                "endpoints",
                "Ends O_Cancelled",
                {"end_activities": ["O_Cancelled"], "mode": "keep"},
            ),
        ],
    )
    assert chained["case_ids"] == ["CASE_C"]
    assert chained["summary"]["denominator"] == 4


def test_process_map_dfg_and_overview_general_purpose(tmp_path):
    xes_path = write_xes(tmp_path, _comprehensive_traces(), "dfg.xes")
    log = prepare_event_log(load_xes(xes_path))["event_log"]

    ov = generate_overview(log)
    assert ov["total_cases"] == 4
    assert ov["median_cycle_time_days"] is not None
    assert ov["activity_case_frequency"]["A_Create Application"] == 4

    dfg = compute_dfg_statistics(log)
    assert dfg["total_cases"] == 4
    assert dfg["start_activities"]["A_Create Application"] == 4

    dot_freq, rows_freq = build_disco_dfg_graph(
        dfg, metric_mode="frequency_abs", activity_pct=100, path_pct=100
    )
    dot_perf, rows_perf = build_disco_dfg_graph(
        dfg, metric_mode="performance_mean", activity_pct=75, path_pct=60
    )
    assert len(rows_freq) > 0
    assert len(rows_perf) > 0
    assert "__START__" in dot_freq.source
    assert "__END__" in dot_perf.source

    if ensure_graphviz_in_path():
        svg_bytes = dot_freq.pipe(format="svg")
        assert b"<svg" in svg_bytes
