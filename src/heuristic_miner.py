"""Process discovery dengan Heuristic Miner (PM4Py)."""

from __future__ import annotations

import math
import time
from typing import Any

import pm4py

from src.alpha_miner import DiscoveryError
from src.contracts import DiscoveryResult, create_discovery_result

ALGORITHM_NAME = "Heuristic Miner"


def _validate_threshold(name: str, value: float) -> float:
    """Memastikan parameter threshold berupa float finite pada rentang [0.0, 1.0]."""
    try:
        numeric = float(value)
    except (TypeError, ValueError) as error:
        raise DiscoveryError(f"Parameter '{name}' harus berupa angka: {value!r}") from error
    if not math.isfinite(numeric) or numeric < 0.0 or numeric > 1.0:
        raise DiscoveryError(
            f"Parameter '{name}' harus berada di rentang [0.0, 1.0], bukan {numeric}."
        )
    return numeric


def run_heuristic_miner(
    event_log: Any,
    *,
    dependency_threshold: float = 0.5,
    and_threshold: float = 0.65,
    loop_two_threshold: float = 0.5,
    is_subset: bool = False,
    subset_note: str | None = None,
) -> DiscoveryResult:
    """
    Menjalankan Heuristic Miner pada event log aktif dan mengembalikan Petri Net.
    Waktu yang dicatat hanya pemanggilan discovery (tanpa impor dan render).
    """
    if event_log is None:
        raise DiscoveryError("Event log belum dimuat.")

    try:
        num_cases = len(event_log)
    except TypeError as error:
        raise DiscoveryError(
            f"Format event log tidak valid untuk Heuristic Miner: {error}"
        ) from error

    if num_cases == 0:
        raise DiscoveryError("Event log kosong: tidak ada case untuk di-discovery.")

    num_events = 0
    missing_activity = 0
    for trace in event_log:
        for ev in trace:
            num_events += 1
            act = ev.get("concept:name") if hasattr(ev, "get") else None
            if act is None or (isinstance(act, str) and not act.strip()):
                missing_activity += 1

    if num_events == 0:
        raise DiscoveryError("Event log tidak memiliki event.")

    if missing_activity > 0:
        raise DiscoveryError(
            f"Terdapat {missing_activity} event tanpa atribut aktivitas 'concept:name'."
        )

    dep = _validate_threshold("dependency_threshold", dependency_threshold)
    and_t = _validate_threshold("and_threshold", and_threshold)
    loop2 = _validate_threshold("loop_two_threshold", loop_two_threshold)

    start = time.perf_counter()
    try:
        net, im, fm = pm4py.discover_petri_net_heuristics(
            event_log,
            dependency_threshold=dep,
            and_threshold=and_t,
            loop_two_threshold=loop2,
        )
    except Exception as error:
        raise DiscoveryError(f"Heuristic Miner gagal dijalankan: {error}") from error
    elapsed = time.perf_counter() - start

    if net is None:
        raise DiscoveryError("Heuristic Miner menghasilkan model Petri net kosong (None).")

    return create_discovery_result(
        algorithm=ALGORITHM_NAME,
        parameters={
            "dependency_threshold": dep,
            "and_threshold": and_t,
            "loop_two_threshold": loop2,
        },
        net=net,
        im=im,
        fm=fm,
        num_cases=num_cases,
        num_events=num_events,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
        discovery_seconds=elapsed,
        is_subset=is_subset,
        subset_note=subset_note,
    )
