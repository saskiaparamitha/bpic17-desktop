"""
Modul analisis Exercise 11.22 (eventually-follows filter).

Aturan bisnis:
Case lolos bila terdapat posisi event i dan j pada trace sehingga:

    i < j
    activity[i] == "O_Cancelled"
    activity[j] == "O_Accepted"

Ini adalah pola *eventually follows*, bukan *directly follows*: event
O_Cancelled boleh diikuti oleh sejumlah event penyela sebelum O_Accepted.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from src.contracts import AnalysisResult, create_analysis_result
from src.data_loader import get_trace_case_id, load_xes
from src.overview import format_timestamp, get_event_timestamp

ACTIVITY_CANCELLED = "O_Cancelled"
ACTIVITY_ACCEPTED = "O_Accepted"

_EVIDENCE_ROLE_CANCELLED = "cancelled"
_EVIDENCE_ROLE_ACCEPTED = "accepted"


def _activity(event: Any) -> str:
    """Mengambil nama aktivitas event sebagai string."""
    name = event.get("concept:name")
    return "" if name is None else str(name)


def find_cancelled_accepted_pairs(trace: Any) -> list[tuple[int, int]]:
    """
    Mencari seluruh pasangan (i, j) pada trace dengan i < j,
    activity[i] == O_Cancelled, dan activity[j] == O_Accepted.

    Setiap O_Cancelled dipasangkan dengan O_Accepted *pertama* yang muncul
    setelahnya. Event penyela diabaikan sehingga perilaku ini sesuai
    definisi eventually follows.

    Indeks yang dikembalikan adalah indeks asli trace (0-based) tanpa
    pengurutan ulang, sehingga posisi mengikuti urutan aktual trace.
    """
    pairs: list[tuple[int, int]] = []
    for i, event in enumerate(trace):
        if _activity(event) != ACTIVITY_CANCELLED:
            continue
        for j in range(i + 1, len(trace)):
            if _activity(trace[j]) == ACTIVITY_ACCEPTED:
                pairs.append((i, j))
                break
    return pairs


def _build_evidence(
    case_id: str,
    trace: Any,
    pairs: list[tuple[int, int]],
) -> list[dict[str, Any]]:
    """
    Membentuk baris evidence untuk seluruh pasangan pada satu case.

    Setiap pasangan menghasilkan tepat dua baris (role cancelled dan accepted)
    dengan pair_id yang sama. Nomor pair_id berurutan 1..n tanpa celah.
    """
    evidence: list[dict[str, Any]] = []

    for pair_number, (cancelled_index, accepted_index) in enumerate(pairs, start=1):
        cancelled_event = trace[cancelled_index]
        accepted_event = trace[accepted_index]
        note = (
            f"{ACTIVITY_CANCELLED} (posisi {cancelled_index + 1}) eventually "
            f"precedes {ACTIVITY_ACCEPTED} (posisi {accepted_index + 1})"
        )

        for role, index, event in (
            (_EVIDENCE_ROLE_CANCELLED, cancelled_index, cancelled_event),
            (_EVIDENCE_ROLE_ACCEPTED, accepted_index, accepted_event),
        ):
            event_activity = _activity(event)
            timestamp = format_timestamp(get_event_timestamp(event))
            evidence.append(
                {
                    "case_id": case_id,
                    "pair_id": pair_number,
                    "role": role,
                    "event_index": index + 1,
                    "position": index + 1,
                    "concept:name": event_activity,
                    "activity": event_activity,
                    "time:timestamp": timestamp,
                    "timestamp": timestamp,
                    "lifecycle:transition": event.get("lifecycle:transition"),
                    "org:resource": event.get("org:resource"),
                    "evidence_note": note,
                }
            )

    return evidence


def _build_per_case(
    case_id: str,
    trace: Any,
    pairs: list[tuple[int, int]],
) -> dict[str, Any]:
    """Membentuk ringkasan pasangan pembukti untuk satu case."""
    return {
        "case_id": case_id,
        "pair_count": len(pairs),
        "pair_ids": list(range(1, len(pairs) + 1)),
        "pairs": [
            {
                "pair_id": pair_number,
                "cancelled_index": cancelled_index + 1,
                "accepted_index": accepted_index + 1,
            }
            for pair_number, (cancelled_index, accepted_index) in enumerate(
                pairs, start=1
            )
        ],
        "cancelled_positions": [cancelled_index + 1 for cancelled_index, _ in pairs],
        "accepted_positions": [accepted_index + 1 for _, accepted_index in pairs],
        "first_cancelled": format_timestamp(
            get_event_timestamp(trace[pairs[0][0]])
        ),
        "first_accepted": format_timestamp(
            get_event_timestamp(trace[pairs[0][1]])
        ),
    }


def analyze_1122(event_log: Any) -> AnalysisResult:
    """
    Exercise 11.22: case dengan O_Cancelled yang eventually diikuti O_Accepted.

    Setiap case diproses secara independen pada urutan trace aslinya, dihitung
    maksimal satu kali, dan trace asli tidak diubah.
    """
    if event_log is None:
        raise ValueError("Objek event_log tidak boleh bernilai None.")

    case_ids: list[str] = []
    evidence: list[dict[str, Any]] = []
    per_case: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    total_cases = 0

    for trace in event_log:
        if len(trace) == 0:
            continue

        raw_case_id = get_trace_case_id(trace)
        if raw_case_id is None:
            raise ValueError("Ditemukan trace tanpa atribut Case ID.")

        case_id = str(raw_case_id).strip()
        if case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)
        total_cases += 1

        pairs = find_cancelled_accepted_pairs(trace)
        if not pairs:
            continue

        case_ids.append(case_id)
        evidence.extend(_build_evidence(case_id, trace, pairs))
        per_case.append(_build_per_case(case_id, trace, pairs))

    matching_cases = len(case_ids)
    return create_analysis_result(
        exercise_code="11.22",
        rule_description=(
            f"Case dengan minimal satu event '{ACTIVITY_CANCELLED}' yang "
            f"eventually diikuti event '{ACTIVITY_ACCEPTED}' pada posisi trace "
            "yang lebih akhir (i < j, event penyela diperbolehkan; satu case "
            "dihitung satu kali)."
        ),
        summary={
            "case_count": matching_cases,
            "total_cases": total_cases,
            "denominator": total_cases,
            "percentage": (
                (matching_cases / total_cases) * 100.0 if total_cases else 0.0
            ),
            "cancelled_activity": ACTIVITY_CANCELLED,
            "accepted_activity": ACTIVITY_ACCEPTED,
            "pair_count": sum(item["pair_count"] for item in per_case),
        },
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def _main() -> None:
    parser = argparse.ArgumentParser(
        description="Verifikasi mandiri Exercise 11.22 pada berkas XES."
    )
    parser.add_argument(
        "xes_path",
        help="Path menuju berkas event log .xes",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Tampilkan hasil lengkap dalam format JSON.",
    )
    args = parser.parse_args()

    loaded = load_xes(args.xes_path)
    result = analyze_1122(loaded["event_log"])

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    summary = result["summary"]
    print(f"File: {loaded['file_name']} | Total case: {loaded['total_cases']:,}")
    print(f"\n[{result['exercise_code']}] {result['rule_description']}")
    print(
        f"case_count = {summary['case_count']} dari {summary['denominator']} case "
        f"({summary['percentage']:.4f}%)"
    )
    print(f"total pasangan pembukti: {summary['pair_count']}")
    for item in result["per_case"][:5]:
        print(
            f"  {item['case_id']}: {item['pair_count']} pasangan, "
            f"posisi cancelled={item['cancelled_positions']}, "
            f"accepted={item['accepted_positions']}"
        )


if __name__ == "__main__":
    _main()
