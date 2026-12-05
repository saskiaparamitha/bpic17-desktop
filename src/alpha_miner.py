"""Process discovery dengan Alpha Miner (PM4Py, pengaturan default)."""

from __future__ import annotations

import time
from typing import Any

import pm4py

from src.contracts import DiscoveryResult, create_discovery_result

ALGORITHM_NAME = "Alpha Miner"


class DiscoveryError(Exception):
    """Kegagalan proses discovery dengan pesan yang jelas untuk GUI."""


def run_alpha_miner(
    event_log: Any,
    *,
    is_subset: bool = False,
    subset_note: str | None = None,
) -> DiscoveryResult:
    """
    Menjalankan Alpha Miner default pada event log aktif.
    Waktu yang dicatat hanya pemanggilan discovery (tanpa impor dan render).
    """
    if event_log is None:
        raise DiscoveryError("Event log belum dimuat.")

    try:
        num_cases = len(event_log)
    except TypeError as error:
        raise DiscoveryError(
            f"Format event log tidak valid untuk Alpha Miner: {error}"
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

    start = time.perf_counter()
    try:
        net, im, fm = pm4py.discover_petri_net_alpha(event_log)
    except Exception as error:
        raise DiscoveryError(f"Alpha Miner gagal dijalankan: {error}") from error
    elapsed = time.perf_counter() - start

    if net is None:
        raise DiscoveryError("Alpha Miner menghasilkan model Petri net kosong (None).")

    return create_discovery_result(
        algorithm=ALGORITHM_NAME,
        parameters={"setting": "default"},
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