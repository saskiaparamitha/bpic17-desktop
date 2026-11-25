"""
Unit test Exercise 11.22 menggunakan event log XES sintetis.

Seluruh skenario diuji tanpa dataset BPIC17 asli. Satu case dihitung satu kali
meskipun memiliki beberapa pasangan O_Cancelled -> O_Accepted.
"""

from __future__ import annotations

from collections import defaultdict

import pytest
from pm4py.objects.log.obj import EventLog

from src.analysis_1122 import analyze_1122
from src.data_loader import load_xes
from helpers import event

CANCELLED = "O_Cancelled"
ACCEPTED = "O_Accepted"
OTHER = "W_Call after offers"

CONTRACT_KEYS = {
    "exercise_code",
    "rule_description",
    "summary",
    "case_ids",
    "evidence",
    "per_case",
}


def ts(day: int, hour: int = 0) -> str:
    """Timestamp sintetis yang mudah dibaca."""
    return f"2017-01-{day:02d}T{hour:02d}:00:00.000+00:00"


@pytest.fixture
def run(xes_writer):
    """Menjalankan analisis 11.22 pada XES sintetis yang ditulis fixture."""

    def _run(traces: list[dict]):
        return analyze_1122(load_xes(xes_writer(traces))["event_log"])

    return _run


def evidence_by_pair(result) -> dict[tuple[str, int], list[dict]]:
    """Mengelompokkan evidence berdasarkan (case_id, pair_id)."""
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in result["evidence"]:
        grouped[(row["case_id"], row["pair_id"])].append(row)
    return dict(grouped)


# ---------------------------------------------------------------------------
# 1. O_Cancelled langsung diikuti O_Accepted
# ---------------------------------------------------------------------------
def test_cancelled_directly_followed_by_accepted_matches(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event(CANCELLED, ts(1)), event(ACCEPTED, ts(2))],
        }]
    )

    assert result["case_ids"] == ["C1"]
    assert result["summary"]["case_count"] == 1
    assert result["per_case"][0]["pair_count"] == 1
    assert len(result["evidence"]) == 2


# ---------------------------------------------------------------------------
# 2. O_Cancelled diikuti aktivitas lain lalu O_Accepted (eventually follows)
# ---------------------------------------------------------------------------
def test_cancelled_with_intervening_activity_still_matches(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [
                event(CANCELLED, ts(1)),
                event(OTHER, ts(2)),
                event("A_Submitted", ts(3)),
                event(ACCEPTED, ts(4)),
            ],
        }]
    )

    assert result["case_ids"] == ["C1"]
    by_role = {row["role"]: row for row in result["evidence"]}
    assert by_role["cancelled"]["event_index"] < by_role["accepted"]["event_index"]
    assert by_role["cancelled"]["event_index"] == 1
    assert by_role["accepted"]["event_index"] == 4


# ---------------------------------------------------------------------------
# 3. O_Accepted sebelum O_Cancelled
# ---------------------------------------------------------------------------
def test_accepted_before_cancelled_does_not_match(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event(ACCEPTED, ts(1)), event(CANCELLED, ts(2))],
        }]
    )

    assert result["case_ids"] == []
    assert result["summary"]["case_count"] == 0
    assert result["summary"]["percentage"] == 0.0
    assert result["evidence"] == []
    assert result["per_case"] == []


# ---------------------------------------------------------------------------
# 4. Hanya O_Cancelled
# ---------------------------------------------------------------------------
def test_only_cancelled_does_not_match(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event(CANCELLED, ts(1)), event(OTHER, ts(2))],
        }]
    )

    assert result["case_ids"] == []
    assert result["summary"]["total_cases"] == 1


# ---------------------------------------------------------------------------
# 5. Hanya O_Accepted
# ---------------------------------------------------------------------------
def test_only_accepted_does_not_match(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event(ACCEPTED, ts(1)), event(OTHER, ts(2))],
        }]
    )

    assert result["case_ids"] == []
    assert result["summary"]["total_cases"] == 1


# ---------------------------------------------------------------------------
# 6. Tidak ada kedua aktivitas
# ---------------------------------------------------------------------------
def test_without_target_activities_does_not_match(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event("A_Create Application", ts(1)), event(OTHER, ts(2))],
        }]
    )

    assert result["case_ids"] == []
    assert result["evidence"] == []


# ---------------------------------------------------------------------------
# 7. Beberapa pasangan dalam satu case -> dihitung satu case
# ---------------------------------------------------------------------------
def test_multiple_pairs_counted_as_single_case(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [
                event(CANCELLED, ts(1)),
                event(ACCEPTED, ts(2)),
                event(CANCELLED, ts(3)),
                event(ACCEPTED, ts(4)),
            ],
        }]
    )

    assert result["case_ids"] == ["C1"]
    assert result["summary"]["case_count"] == 1
    assert result["per_case"][0]["pair_count"] == 2
    assert result["per_case"][0]["pair_ids"] == [1, 2]
    assert len(result["evidence"]) == 4
    assert result["summary"]["pair_count"] == 2


# ---------------------------------------------------------------------------
# 8. Kombinasi beberapa case + Case ID duplikat
# ---------------------------------------------------------------------------
def test_multiple_cases_and_duplicate_case_id(run):
    matching = [event(CANCELLED, ts(1)), event(ACCEPTED, ts(2))]
    result = run(
        [
            {"case_id": "MATCH", "events": matching},
            {"case_id": "NO_MATCH", "events": [event(ACCEPTED, ts(3)), event(CANCELLED, ts(4))]},
            {"case_id": "MATCH", "events": matching},
        ]
    )

    assert result["case_ids"] == ["MATCH"]
    assert result["summary"]["case_count"] == 1
    assert result["summary"]["total_cases"] == 2


# ---------------------------------------------------------------------------
# 9. Event log kosong
# ---------------------------------------------------------------------------
def test_empty_event_log():
    # load_xes menolak berkas tanpa trace, sehingga log kosong diuji langsung
    # dengan EventLog PM4Py yang kosong.
    result = analyze_1122(EventLog())

    assert result["case_ids"] == []
    assert result["summary"]["case_count"] == 0
    assert result["summary"]["total_cases"] == 0
    assert result["summary"]["percentage"] == 0.0
    assert result["summary"]["denominator"] == 0
    assert result["evidence"] == []
    assert result["per_case"] == []


def test_none_event_log_raises_value_error():
    with pytest.raises(ValueError):
        analyze_1122(None)


# ---------------------------------------------------------------------------
# 10. Persentase dan denominator
# ---------------------------------------------------------------------------
def test_percentage_and_denominator_are_correct(run):
    result = run(
        [
            {
                "case_id": "MATCH",
                "events": [event(CANCELLED, ts(1)), event(ACCEPTED, ts(2))],
            },
            {"case_id": "C2", "events": [event(OTHER, ts(1))]},
            {"case_id": "C3", "events": [event(CANCELLED, ts(1))]},
            {"case_id": "C4", "events": [event(ACCEPTED, ts(1))]},
        ]
    )

    assert result["summary"]["case_count"] == 1
    assert result["summary"]["denominator"] == 4
    assert result["summary"]["total_cases"] == 4
    assert result["summary"]["percentage"] == pytest.approx(25.0)


# ---------------------------------------------------------------------------
# 11. Timestamp identik tidak merusak urutan trace
# ---------------------------------------------------------------------------
def test_identical_timestamp_uses_trace_order(run):
    same = ts(1, 12)
    result = run(
        [
            {
                "case_id": "CANCELLED_FIRST",
                "events": [event(CANCELLED, same), event(ACCEPTED, same)],
            },
            {
                "case_id": "ACCEPTED_FIRST",
                "events": [event(ACCEPTED, same), event(CANCELLED, same)],
            },
        ]
    )

    assert result["case_ids"] == ["CANCELLED_FIRST"]
    assert result["summary"]["total_cases"] == 2


# ---------------------------------------------------------------------------
# 12. Event log asli tidak berubah
# ---------------------------------------------------------------------------
def test_event_log_is_not_mutated(xes_writer):
    traces = [
        {
            "case_id": "C1",
            "events": [event(CANCELLED, ts(1)), event(ACCEPTED, ts(2))],
        },
        {
            "case_id": "C2",
            "events": [event(OTHER, ts(3))],
        },
    ]
    event_log = load_xes(xes_writer(traces))["event_log"]

    def snapshot(log):
        return [
            (
                trace.attributes.get("concept:name"),
                [ev.get("concept:name") for ev in trace],
                [ev.get("time:timestamp") for ev in trace],
            )
            for trace in log
        ]

    before = snapshot(event_log)
    analyze_1122(event_log)
    assert snapshot(event_log) == before


# ---------------------------------------------------------------------------
# Invarian evidence & kontrak
# ---------------------------------------------------------------------------
def test_evidence_pair_invariants(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [
                event(CANCELLED, ts(1)),
                event(ACCEPTED, ts(2)),
                event(CANCELLED, ts(3)),
                event(OTHER, ts(4)),
                event(ACCEPTED, ts(5)),
            ],
        }]
    )

    grouped = evidence_by_pair(result)
    assert set(grouped) == {("C1", 1), ("C1", 2)}

    for rows in grouped.values():
        assert len(rows) == 2
        roles = {row["role"] for row in rows}
        assert roles == {"cancelled", "accepted"}

        cancelled_row = next(row for row in rows if row["role"] == "cancelled")
        accepted_row = next(row for row in rows if row["role"] == "accepted")
        assert cancelled_row["concept:name"] == CANCELLED
        assert accepted_row["concept:name"] == ACCEPTED
        assert cancelled_row["event_index"] < accepted_row["event_index"]
        assert cancelled_row["position"] == cancelled_row["event_index"]

    assert result["per_case"][0]["pair_ids"] == [1, 2]
    assert result["per_case"][0]["cancelled_positions"] == [1, 3]
    assert result["per_case"][0]["accepted_positions"] == [2, 5]


def test_analysis_result_contract(run):
    result = run(
        [{
            "case_id": "C1",
            "events": [event(CANCELLED, ts(1)), event(ACCEPTED, ts(2))],
        }]
    )

    assert set(result) == CONTRACT_KEYS
    assert result["exercise_code"] == "11.22"
    assert len(result["case_ids"]) == result["summary"]["case_count"]
    assert len(result["per_case"]) == result["summary"]["case_count"]
    assert isinstance(result["rule_description"], str) and result["rule_description"]
