from __future__ import annotations

import argparse
import json
from typing import Any

from src.contracts import AnalysisResult, create_analysis_result
from src.data_loader import get_trace_case_id, load_xes
from src.overview import get_event_timestamp

TARGET_ACTIVITY = "W_Assess Potential Fraud"
_TARGET_NORM = TARGET_ACTIVITY.casefold()
COMPLETE = "complete"


def _ts(event: Any) -> str:
    t = get_event_timestamp(event)
    return t.isoformat() if hasattr(t, "isoformat") else str(t)


def _is_target_complete(event: Any) -> bool:
    name = event.get("concept:name")
    if name is None or str(name).strip().casefold() != _TARGET_NORM:
        return False
    return str(event.get("lifecycle:transition", "")).strip().lower() == COMPLETE

def collect_complete_cases(
    event_log: Any, min_count: int = 2
) -> tuple[list[tuple[str, list[tuple[int, Any]]]], int]:
    if event_log is None:
        raise ValueError("Objek event_log tidak boleh bernilai None.")

    seen: set[str] = set()
    total = 0
    out: list[tuple[str, list[tuple[int, Any]]]] = []

    for trace in event_log:
        if len(trace) == 0:
            continue
        raw = get_trace_case_id(trace)
        if raw is None:
            raise ValueError("Ditemukan trace tanpa atribut Case ID.")
        case_id = str(raw).strip()
        if case_id in seen:
            continue
        seen.add(case_id)
        total += 1

        if sum(1 for e in trace if _is_target_complete(e)) < min_count:
            continue

        ordered = sorted(enumerate(trace), key=lambda x: (get_event_timestamp(x[1]), x[0]))
        matched = [
            (pos, ev)
            for pos, (_, ev) in enumerate(ordered, start=1)
            if _is_target_complete(ev)
        ]
        out.append((case_id, matched))

    return out, total


def _evidence_row(case_id: str, pos: int, event: Any, note: str) -> dict[str, Any]:
    ts = _ts(event)
    act = str(event.get("concept:name", ""))
    return {
        "case_id": case_id,
        "event_index": pos,
        "concept:name": act,
        "activity": act,
        "time:timestamp": ts,
        "timestamp": ts,
        "lifecycle:transition": event.get("lifecycle:transition"),
        "org:resource": event.get("org:resource"),
        "evidence_note": note,
    }


def analyze_115(event_log: Any) -> AnalysisResult:
    cases, total = collect_complete_cases(event_log, 2)
    return _build_115(cases, total)


def _build_115(cases: list, total: int) -> AnalysisResult:
    case_ids: list[str] = []
    evidence: list[dict[str, Any]] = []
    per_case: list[dict[str, Any]] = []

    for case_id, matched in cases:
        case_ids.append(case_id)
        for pos, ev in matched:
            evidence.append(
                _evidence_row(case_id, pos, ev, f"{TARGET_ACTIVITY} berstatus complete")
            )
        per_case.append(
            {
                "case_id": case_id,
                "complete_count": len(matched),
                "first_complete": _ts(matched[0][1]),
                "last_complete": _ts(matched[-1][1]),
                "resources": [m[1].get("org:resource") for m in matched],
            }
        )

    n = len(case_ids)
    return create_analysis_result(
        exercise_code="11.15",
        rule_description=(
            f"Case dengan aktivitas '{TARGET_ACTIVITY}' berstatus lifecycle:transition = "
            "complete minimal 2 kali (schedule/start/abort tidak dihitung; satu case "
            "dihitung satu kali)."
        ),
        summary={
            "case_count": n,
            "total_cases": total,
            "percentage": (n / total * 100.0) if total else 0.0,
            "activity": TARGET_ACTIVITY,
            "min_complete_occurrence": 2,
        },
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )

_EMPTY_RESOURCES = {"", "none", "nan", "null"}


def _valid_resource(resource: Any) -> bool:
    if resource is None:
        return False
    return str(resource).strip().casefold() not in _EMPTY_RESOURCES


def _build_118(cases: list, total: int) -> AnalysisResult:
    case_ids: list[str] = []
    evidence: list[dict[str, Any]] = []
    per_case: list[dict[str, Any]] = []

    for case_id, matched in cases:
        groups: dict[str, list[tuple[int, Any]]] = {}
        for pos, ev in matched:
            res = ev.get("org:resource")
            if _valid_resource(res):
                groups.setdefault(str(res).strip(), []).append((pos, ev))

        repeated = {r: g for r, g in groups.items() if len(g) >= 2}
        if not repeated:
            continue

        case_ids.append(case_id)
        rows = sorted((pe for g in repeated.values() for pe in g), key=lambda x: x[0])
        for pos, ev in rows:
            evidence.append(
                _evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"{TARGET_ACTIVITY} complete oleh resource yang berulang: "
                    f"{str(ev.get('org:resource')).strip()}",
                )
            )
        per_case.append(
            {
                "case_id": case_id,
                "complete_count": len(matched),
                "repeated_resources": {r: len(g) for r, g in repeated.items()},
                "resources": [m[1].get("org:resource") for m in matched],
            }
        )

    n = len(case_ids)
    return create_analysis_result(
        exercise_code="11.18",
        rule_description=(
            f"Case dengan aktivitas '{TARGET_ACTIVITY}' berstatus complete minimal 2 kali "
            "oleh org:resource yang identik dalam satu case. Resource kosong/None/NaN "
            "tidak dianggap resource yang sama."
        ),
        summary={
            "case_count": n,
            "total_cases": total,
            "percentage": (n / total * 100.0) if total else 0.0,
            "activity": TARGET_ACTIVITY,
            "min_same_resource_complete": 2,
            "candidate_cases_115": len(cases),
        },
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def analyze_118(event_log: Any) -> AnalysisResult:
    cases, total = collect_complete_cases(event_log, 2)
    return _build_118(cases, total)


def run_all_115_118(event_log: Any) -> dict[str, AnalysisResult]:
    cases, total = collect_complete_cases(event_log, 2)
    return {"11.15": _build_115(cases, total), "11.18": _build_118(cases, total)}


def _main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("xes_path")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    loaded = load_xes(args.xes_path)
    results = run_all_115_118(loaded["event_log"])

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False, default=str))
        return

    print(f"File: {loaded['file_name']} | Total case: {loaded['total_cases']:,}")
    for code, res in results.items():
        s = res["summary"]
        print(f"\n[{code}] {res['rule_description']}")
        print(f"case_count = {s['case_count']} ({s['percentage']:.4f}%)")
        print(f"len(case_ids)==case_count: {len(res['case_ids']) == s['case_count']}")
        print("semua evidence complete: "
              f"{all(str(e['lifecycle:transition']).strip().lower() == COMPLETE for e in res['evidence'])}")
        if code == "11.18":
            print("resource kosong di evidence: "
                  f"{any(not _valid_resource(e['org:resource']) for e in res['evidence'])}")
        for pc in res["per_case"][:5]:
            extra = pc.get("repeated_resources", pc.get("resources"))
            print(f"  {pc['case_id']}: {pc['complete_count']}x complete, {extra}")


if __name__ == "__main__":
    _main()