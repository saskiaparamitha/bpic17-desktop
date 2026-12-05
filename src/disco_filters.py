"""
Mesin filter event log general-purpose level case/trace bergaya Fluxicon Disco.

Menyediakan 6 jenis filter standar process mining yang bekerja secara dinamis
pada sembarang berkas XES (BPIC17, Sepsis Log, maupun event log lainnya):
1. attribute   : Attribute Filter (Mandatory / Case Contains atau Forbidden / Exclude)
2. endpoints   : Endpoints Filter (Start Activity dan/atau End Activity)
3. follower    : Follower & Rework Filter (Eventually/Directly Follows, Min Occurrences,
                 filter Lifecycle, dan syarat Same/Different Resource)
4. performance : Performance Filter (rentang Case Duration & panjang trace)
5. timeframe   : Timeframe Filter (rentang waktu Contained / Intersecting)
6. variation   : Variation & Case ID Filter (Top-K Variants, urutan variant, atau Case ID)

Prinsip integritas wajib:
- Evaluasi selalu dilakukan pada level case unik (1 case dihitung maksimal 1 kali).
- Trace yang lolos dipertahankan secara UTUH (tidak ada event yang dihapus) sehingga
  perhitungan cycle time selalu akurat dari event pertama hingga event terakhir trace asli.
- Denominator persentase selalu merujuk pada total seluruh case unik log dasar sebelum filter.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pm4py.objects.log.obj import EventLog

from src.contracts import AnalysisResult, FilterRule, create_analysis_result
from src.data_loader import get_event_resource, get_trace_case_id
from src.overview import (
    calculate_case_duration,
    extract_trace_variants,
    format_timestamp,
    get_event_timestamp,
)

FILTER_TYPE_LABELS = {
    "attribute": "Attribute Filter (Contains / Exclude)",
    "endpoints": "Endpoints Filter (Start / End Activity)",
    "follower": "Follower & Rework Filter (Urutan / Pengulangan / Resource)",
    "performance": "Performance Filter (Durasi Case / Jumlah Event)",
    "timeframe": "Timeframe Filter (Rentang Waktu)",
    "variation": "Variation / Case ID Filter",
}

_EMPTY_RESOURCE_TOKENS = {"", "none", "nan", "null"}


def _is_valid_resource(value: Any) -> bool:
    if value is None:
        return False
    return str(value).strip().casefold() not in _EMPTY_RESOURCE_TOKENS


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _to_utc_datetime(value: Any) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise ValueError(f"Format waktu tidak valid: {value}")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _ordered_events_with_pos(trace: Any) -> list[tuple[int, Any]]:
    indexed = list(enumerate(trace))
    ordered = sorted(
        indexed,
        key=lambda item: (get_event_timestamp(item[1]), item[0]),
    )
    return [(pos, ev) for pos, (_, ev) in enumerate(ordered, start=1)]


def _build_evidence_row(
    case_id: str,
    event_index: int,
    event: Any,
    note: str,
    resource_attr: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ts = format_timestamp(get_event_timestamp(event))
    act = _clean_text(event.get("concept:name"))
    res_val = (
        event.get(resource_attr)
        if resource_attr and event.get(resource_attr) is not None
        else get_event_resource(event)
    )
    row: dict[str, Any] = {
        "case_id": case_id,
        "event_index": event_index,
        "concept:name": act,
        "activity": act,
        "time:timestamp": ts,
        "timestamp": ts,
        "lifecycle:transition": event.get("lifecycle:transition"),
        "org:resource": res_val,
        "evidence_note": note,
    }
    if extra:
        row.update(extra)
    return row


def _eval_attribute_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    attribute = _clean_text(params.get("attribute") or "concept:name")
    raw_values = params.get("values") or []
    if isinstance(raw_values, str):
        raw_values = [v.strip() for v in raw_values.split(",") if v.strip()]
    mode = str(params.get("mode") or "mandatory").strip().lower()
    case_insensitive = bool(params.get("case_insensitive", False))

    if not raw_values:
        return True, [], {}

    target_set = (
        {str(v).strip().casefold() for v in raw_values}
        if case_insensitive
        else {str(v).strip() for v in raw_values}
    )

    matched: list[tuple[int, Any, str]] = []
    for pos, ev in ordered:
        raw_val = ev.get(attribute)
        if raw_val is None and attribute == "org:resource" and default_resource_attr:
            raw_val = ev.get(default_resource_attr)
        if raw_val is None:
            continue
        val_str = str(raw_val).strip()
        cmp_val = val_str.casefold() if case_insensitive else val_str
        if cmp_val in target_set:
            matched.append((pos, ev, val_str))

    if mode == "forbidden":
        if matched:
            return False, [], {}
        first_pos, first_ev = ordered[0]
        return (
            True,
            [
                _build_evidence_row(
                    case_id,
                    first_pos,
                    first_ev,
                    f"Lolos pengecualian: tidak memuat {attribute} dalam {list(raw_values)}",
                    resource_attr=default_resource_attr,
                )
            ],
            {"matched_event_count": 0},
        )

    # Default: mandatory (case contains minimal 1 event yang cocok)
    if not matched:
        return False, [], {}

    ev_rows = [
        _build_evidence_row(
            case_id,
            pos,
            ev,
            f"Attribute '{attribute}' == '{val_str}' (Contains)",
            resource_attr=default_resource_attr,
        )
        for pos, ev, val_str in matched
    ]
    return True, ev_rows, {"matched_event_count": len(matched)}


def _eval_endpoints_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    start_acts = [str(v).strip() for v in (params.get("start_activities") or []) if str(v).strip()]
    end_acts = [str(v).strip() for v in (params.get("end_activities") or []) if str(v).strip()]
    mode = str(params.get("mode") or "keep").strip().lower()

    if not start_acts and not end_acts:
        return True, [], {}

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    first_name = _clean_text(first_ev.get("concept:name"))
    last_name = _clean_text(last_ev.get("concept:name"))

    start_ok = (first_name in start_acts) if start_acts else True
    end_ok = (last_name in end_acts) if end_acts else True
    matches_pattern = start_ok and end_ok

    passed = (not matches_pattern) if mode == "remove" else matches_pattern
    if not passed:
        return False, [], {}

    ev_rows: list[dict[str, Any]] = []
    if mode == "keep":
        if start_acts:
            ev_rows.append(
                _build_evidence_row(
                    case_id,
                    first_pos,
                    first_ev,
                    f"Endpoint awal trace adalah '{first_name}'",
                    resource_attr=default_resource_attr,
                )
            )
        if end_acts:
            ev_rows.append(
                _build_evidence_row(
                    case_id,
                    last_pos,
                    last_ev,
                    f"Endpoint akhir trace adalah '{last_name}'",
                    resource_attr=default_resource_attr,
                )
            )
    else:
        ev_rows.append(
            _build_evidence_row(
                case_id,
                last_pos,
                last_ev,
                f"Lolos pengecualian endpoint (awal='{first_name}', akhir='{last_name}')",
                resource_attr=default_resource_attr,
            )
        )

    return True, ev_rows, {"matched_event_count": len(ev_rows)}


def _matches_activity_and_lifecycle(
    event: Any,
    target_activity: str,
    lifecycle: str | None,
    case_insensitive: bool,
) -> bool:
    act = _clean_text(event.get("concept:name"))
    if case_insensitive:
        if act.casefold() != target_activity.casefold():
            return False
    else:
        if act != target_activity:
            return False

    if lifecycle:
        ev_lc = _clean_text(event.get("lifecycle:transition")).lower()
        if ev_lc != lifecycle.strip().lower():
            return False
    return True


def _eval_follower_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    first_act = _clean_text(params.get("first_activity"))
    second_act = _clean_text(params.get("second_activity")) or first_act
    if not first_act:
        return True, [], {}

    relation = str(params.get("relation") or "eventually").strip().lower()
    lifecycle_raw = _clean_text(params.get("lifecycle"))
    lifecycle = None if lifecycle_raw in ("", "(Semua)", "all", "*") else lifecycle_raw
    min_occurrences = max(2, int(params.get("min_occurrences") or 2))
    resource_constraint = str(params.get("resource_constraint") or "any").strip().lower()
    resource_attr = _clean_text(params.get("resource_attribute")) or default_resource_attr
    case_insensitive = bool(params.get("case_insensitive", True))

    same_activity = (
        first_act.casefold() == second_act.casefold()
        if case_insensitive
        else first_act == second_act
    )

    # Mode Rework / Pengulangan aktivitas sama dengan hubungan eventually
    if same_activity and relation == "eventually":
        matched = [
            (pos, ev)
            for pos, ev in ordered
            if _matches_activity_and_lifecycle(ev, first_act, lifecycle, case_insensitive)
        ]
        if len(matched) < min_occurrences:
            return False, [], {}

        lc_tag = f" (lifecycle={lifecycle})" if lifecycle else ""

        if resource_constraint == "any":
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} ke-{idx}/{len(matched)}",
                    resource_attr=resource_attr,
                )
                for idx, (pos, ev) in enumerate(matched, start=1)
            ]
            return True, ev_rows, {
                "complete_count": len(matched),
                "matched_event_count": len(matched),
            }

        if resource_constraint == "same":
            groups: dict[str, list[tuple[int, Any]]] = {}
            for pos, ev in matched:
                res_val = (
                    ev.get(resource_attr)
                    if resource_attr and ev.get(resource_attr) is not None
                    else get_event_resource(ev)
                )
                if _is_valid_resource(res_val):
                    groups.setdefault(str(res_val).strip(), []).append((pos, ev))

            repeated = {r: g for r, g in groups.items() if len(g) >= min_occurrences}
            if not repeated:
                return False, [], {}

            rows_sorted = sorted(
                (pair for grp in repeated.values() for pair in grp),
                key=lambda x: x[0],
            )
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} oleh resource sama: "
                    f"{str(ev.get(resource_attr) if resource_attr and ev.get(resource_attr) is not None else get_event_resource(ev)).strip()}",
                    resource_attr=resource_attr,
                )
                for pos, ev in rows_sorted
            ]
            return True, ev_rows, {
                "complete_count": len(matched),
                "repeated_resources": {r: len(g) for r, g in repeated.items()},
                "matched_event_count": len(ev_rows),
            }

        if resource_constraint == "different":
            valid_items: list[tuple[int, Any, str]] = []
            distinct_res: set[str] = set()
            for pos, ev in matched:
                res_val = (
                    ev.get(resource_attr)
                    if resource_attr and ev.get(resource_attr) is not None
                    else get_event_resource(ev)
                )
                if _is_valid_resource(res_val):
                    r_str = str(res_val).strip()
                    valid_items.append((pos, ev, r_str))
                    distinct_res.add(r_str)
            if len(distinct_res) < 2:
                return False, [], {}
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} oleh resource berbeda: {r_str}",
                    resource_attr=resource_attr,
                )
                for pos, ev, r_str in valid_items
            ]
            return True, ev_rows, {"matched_event_count": len(ev_rows)}

    # Mode Event Pair Ordering (Eventually Follows atau Directly Follows)
    pairs: list[tuple[tuple[int, Any], tuple[int, Any]]] = []
    n = len(ordered)

    def _pair_resource_ok(ev1: Any, ev2: Any) -> bool:
        if resource_constraint == "any":
            return True
        r1 = (
            ev1.get(resource_attr)
            if resource_attr and ev1.get(resource_attr) is not None
            else get_event_resource(ev1)
        )
        r2 = (
            ev2.get(resource_attr)
            if resource_attr and ev2.get(resource_attr) is not None
            else get_event_resource(ev2)
        )
        if not (_is_valid_resource(r1) and _is_valid_resource(r2)):
            return False
        s1, s2 = str(r1).strip(), str(r2).strip()
        return (s1 == s2) if resource_constraint == "same" else (s1 != s2)

    for i in range(n):
        pos_i, ev_i = ordered[i]
        if not _matches_activity_and_lifecycle(ev_i, first_act, lifecycle, case_insensitive):
            continue
        if relation == "directly":
            if i + 1 < n:
                pos_j, ev_j = ordered[i + 1]
                if _matches_activity_and_lifecycle(
                    ev_j, second_act, lifecycle, case_insensitive
                ) and _pair_resource_ok(ev_i, ev_j):
                    pairs.append(((pos_i, ev_i), (pos_j, ev_j)))
        else:
            for j in range(i + 1, n):
                pos_j, ev_j = ordered[j]
                if _matches_activity_and_lifecycle(
                    ev_j, second_act, lifecycle, case_insensitive
                ) and _pair_resource_ok(ev_i, ev_j):
                    pairs.append(((pos_i, ev_i), (pos_j, ev_j)))
                    break

    if not pairs:
        return False, [], {}

    rel_word = "directly followed by" if relation == "directly" else "eventually followed by"
    ev_rows = []
    for pair_id, ((pos_i, ev_i), (pos_j, ev_j)) in enumerate(pairs, start=1):
        note = f"{first_act} (pos {pos_i}) {rel_word} {second_act} (pos {pos_j})"
        ev_rows.append(
            _build_evidence_row(
                case_id,
                pos_i,
                ev_i,
                note,
                resource_attr=resource_attr,
                extra={"pair_id": pair_id, "role": "first"},
            )
        )
        ev_rows.append(
            _build_evidence_row(
                case_id,
                pos_j,
                ev_j,
                note,
                resource_attr=resource_attr,
                extra={"pair_id": pair_id, "role": "second"},
            )
        )

    return True, ev_rows, {
        "pair_count": len(pairs),
        "matched_event_count": len(ev_rows),
    }


def _eval_performance_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    duration_days: float,
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    min_days = params.get("min_duration_days")
    max_days = params.get("max_duration_days")
    min_events = params.get("min_events")
    max_events = params.get("max_events")
    ev_count = len(ordered)

    if min_days is not None and duration_days < float(min_days):
        return False, [], {}
    if max_days is not None and duration_days > float(max_days):
        return False, [], {}
    if min_events is not None and ev_count < int(min_events):
        return False, [], {}
    if max_events is not None and ev_count > int(max_events):
        return False, [], {}

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    note = f"Performance match: durasi {duration_days:.4f} hari ({ev_count} events)"
    ev_rows = [
        _build_evidence_row(case_id, first_pos, first_ev, note, resource_attr=default_resource_attr)
    ]
    if last_pos != first_pos:
        ev_rows.append(
            _build_evidence_row(
                case_id, last_pos, last_ev, note, resource_attr=default_resource_attr
            )
        )
    return True, ev_rows, {"matched_event_count": len(ev_rows)}


def _eval_timeframe_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    start_bound = params.get("start_time")
    end_bound = params.get("end_time")
    mode = str(params.get("mode") or "intersecting").strip().lower()

    if start_bound is None and end_bound is None:
        return True, [], {}

    start_dt = _to_utc_datetime(start_bound) if start_bound is not None else None
    end_dt = _to_utc_datetime(end_bound) if end_bound is not None else None

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    case_start = _to_utc_datetime(get_event_timestamp(first_ev))
    case_end = _to_utc_datetime(get_event_timestamp(last_ev))

    if mode == "contained":
        if start_dt is not None and case_start < start_dt:
            return False, [], {}
        if end_dt is not None and case_end > end_dt:
            return False, [], {}
    else:
        # Intersecting: rentang [case_start, case_end] beririsan dengan [start_dt, end_dt]
        if start_dt is not None and case_end < start_dt:
            return False, [], {}
        if end_dt is not None and case_start > end_dt:
            return False, [], {}

    note = f"Timeframe ({mode}): {format_timestamp(get_event_timestamp(first_ev))} -> {format_timestamp(get_event_timestamp(last_ev))}"
    return (
        True,
        [_build_evidence_row(case_id, first_pos, first_ev, note, resource_attr=default_resource_attr)],
        {"matched_event_count": 1},
    )


def describe_filter_rule(rule: FilterRule) -> str:
    """Membentuk teks deskripsi yang mudah dibaca untuk satu FilterRule."""
    if rule.get("label"):
        return str(rule["label"])

    rtype = rule["rule_type"]
    p = rule.get("params") or {}
    if rtype == "attribute":
        mode_lbl = "Exclude" if str(p.get("mode", "")).lower() == "forbidden" else "Contains"
        return f"Attribute ({mode_lbl}): {p.get('attribute', 'concept:name')} in {p.get('values', [])}"
    if rtype == "endpoints":
        parts = []
        if p.get("start_activities"):
            parts.append(f"Start={p['start_activities']}")
        if p.get("end_activities"):
            parts.append(f"End={p['end_activities']}")
        return f"Endpoints ({p.get('mode', 'keep')}): {', '.join(parts)}"
    if rtype == "follower":
        rel = p.get("relation", "eventually")
        lc = f", lifecycle={p['lifecycle']}" if p.get("lifecycle") else ""
        res = f", resource={p['resource_constraint']}" if p.get("resource_constraint", "any") != "any" else ""
        min_occ = f", min={p.get('min_occurrences', 2)}x" if p.get("first_activity") == p.get("second_activity") else ""
        return f"Follower ({rel}): {p.get('first_activity')} → {p.get('second_activity')}{lc}{min_occ}{res}"
    if rtype == "performance":
        return (
            f"Performance: duration=[{p.get('min_duration_days')}, {p.get('max_duration_days')}] hari, "
            f"events=[{p.get('min_events')}, {p.get('max_events')}]"
        )
    if rtype == "timeframe":
        return f"Timeframe ({p.get('mode', 'intersecting')}): {p.get('start_time')} .. {p.get('end_time')}"
    if rtype == "variation":
        return f"Variation: top_k={p.get('top_k_variants')}, case_ids={len(p.get('case_ids') or [])}"
    return f"Filter ({rtype})"


def apply_filter_chain(
    base_event_log: Any,
    rules: list[FilterRule],
    *,
    result_code: str = "FILTER",
    default_resource_attr: str | None = None,
) -> tuple[EventLog, AnalysisResult]:
    """
    Menerapkan daftar FilterRule secara berantai (logical AND) pada level case/trace.

    Mengembalikan:
        (filtered_event_log, analysis_result)
        - filtered_event_log berisi trace asli secara UTUH untuk setiap case yang lolos.
        - analysis_result mengikuti kontrak AnalysisResult standar (denominator = total case
          pada base_event_log sebelum difilter).
    """
    if base_event_log is None:
        raise ValueError("Objek base_event_log tidak boleh None.")

    # Pra-hitung pemetaan variant jika ada aturan variation
    variation_allowed_cases: dict[int, set[str]] = {}
    for idx, rule in enumerate(rules):
        if rule["rule_type"] == "variation":
            p = rule.get("params") or {}
            allowed: set[str] = set()
            explicit_cids = [str(c).strip() for c in (p.get("case_ids") or []) if str(c).strip()]
            if explicit_cids:
                allowed.update(explicit_cids)
            top_k = p.get("top_k_variants")
            selected_seqs = p.get("variant_sequences")
            if top_k is not None or selected_seqs:
                variants = extract_trace_variants(base_event_log)
                if top_k is not None:
                    for v in variants[: int(top_k)]:
                        allowed.update(v["case_ids"])
                if selected_seqs:
                    seq_set = {tuple(s) for s in selected_seqs}
                    for v in variants:
                        if v["activities"] in seq_set:
                            allowed.update(v["case_ids"])
            variation_allowed_cases[idx] = allowed

    filtered_log = EventLog(
        attributes=dict(getattr(base_event_log, "attributes", {}) or {})
    )
    seen_case_ids: set[str] = set()
    total_cases = 0

    case_ids: list[str] = []
    durations: list[float] = []
    per_case: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []

    for trace in base_event_log:
        if len(trace) == 0:
            continue
        raw_cid = get_trace_case_id(trace)
        if raw_cid is None or not str(raw_cid).strip():
            continue
        case_id = str(raw_cid).strip()
        if case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)
        total_cases += 1

        ordered = _ordered_events_with_pos(trace)
        duration_days = calculate_case_duration(trace)
        dur_val = float(duration_days) if duration_days is not None else 0.0

        passed_all = True
        case_evidence: list[dict[str, Any]] = []
        extra_per_case: dict[str, Any] = {}

        for r_idx, rule in enumerate(rules):
            rtype = rule["rule_type"]
            params = rule.get("params") or {}

            if rtype == "attribute":
                ok, evs, meta = _eval_attribute_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "endpoints":
                ok, evs, meta = _eval_endpoints_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "follower":
                ok, evs, meta = _eval_follower_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "performance":
                ok, evs, meta = _eval_performance_rule(
                    case_id, ordered, dur_val, params, default_resource_attr
                )
            elif rtype == "timeframe":
                ok, evs, meta = _eval_timeframe_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "variation":
                allowed = variation_allowed_cases.get(r_idx, set())
                ok = case_id in allowed
                evs = (
                    [
                        _build_evidence_row(
                            case_id,
                            ordered[0][0],
                            ordered[0][1],
                            "Lolos Variation / Case ID filter",
                            resource_attr=default_resource_attr,
                        )
                    ]
                    if ok
                    else []
                )
                meta = {"matched_event_count": len(evs)}
            else:
                raise ValueError(f"Tipe filter tidak dikenal: {rtype}")

            if not ok:
                passed_all = False
                break
            case_evidence.extend(evs)
            extra_per_case.update(meta)

        if not passed_all:
            continue

        # Trace asli dipertahankan utuh (tidak memotong event)
        filtered_log.append(trace)
        case_ids.append(case_id)
        durations.append(dur_val)
        evidence.extend(case_evidence)

        first_ev = ordered[0][1]
        last_ev = ordered[-1][1]
        pc_entry: dict[str, Any] = {
            "case_id": case_id,
            "event_count": len(ordered),
            "start_time": format_timestamp(get_event_timestamp(first_ev)),
            "end_time": format_timestamp(get_event_timestamp(last_ev)),
            "cycle_time_days": dur_val,
            "duration_days": dur_val,
            "last_activity": _clean_text(last_ev.get("concept:name")),
            "matched_event_count": len(case_evidence),
        }
        pc_entry.update(extra_per_case)
        per_case.append(pc_entry)

    matched_cases = len(case_ids)
    mean_days = sum(durations) / len(durations) if durations else 0.0
    percentage = (matched_cases / total_cases) * 100.0 if total_cases > 0 else 0.0
    rule_desc = (
        " AND ".join(describe_filter_rule(r) for r in rules)
        if rules
        else "Full Event Log (tanpa filter aktif)"
    )

    analysis_result = create_analysis_result(
        exercise_code=result_code,
        rule_description=rule_desc,
        summary={
            "case_count": matched_cases,
            "total_cases": total_cases,
            "denominator": total_cases,
            "percentage": percentage,
            "mean_cycle_time_days": mean_days,
            "unit": "days",
            "active_rule_count": len(rules),
        },
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )

    return filtered_log, analysis_result
