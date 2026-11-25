"""
Helper pembuat event log XES sintetis untuk pengujian.

Modul ini tidak bergantung pada dataset BPIC17 asli dan dipakai bersama oleh
unit test serta integration test.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape


def build_xes_content(traces: list[dict]) -> str:
    """
    Membentuk isi berkas XES dari struktur ringkas.

    Setiap trace: {"case_id": str, "events": [event_dict, ...]}
    Setiap event: {"activity", "timestamp", "lifecycle", "resource"}
    """
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<log xes.version="1.0" xmlns="http://www.xes-standard.org/">',
    ]

    for trace in traces:
        lines.append("<trace>")
        lines.append(
            f'<string key="concept:name" value="{escape(str(trace["case_id"]))}"/>'
        )
        for event in trace.get("events", []):
            lines.append("<event>")
            if event.get("activity") is not None:
                lines.append(
                    f'<string key="concept:name" '
                    f'value="{escape(str(event["activity"]))}"/>'
                )
            if event.get("timestamp") is not None:
                lines.append(
                    f'<date key="time:timestamp" '
                    f'value="{escape(str(event["timestamp"]))}"/>'
                )
            if event.get("lifecycle") is not None:
                lines.append(
                    f'<string key="lifecycle:transition" '
                    f'value="{escape(str(event["lifecycle"]))}"/>'
                )
            if event.get("resource") is not None:
                lines.append(
                    f'<string key="org:resource" '
                    f'value="{escape(str(event["resource"]))}"/>'
                )
            lines.append("</event>")
        lines.append("</trace>")

    lines.append("</log>")
    return "\n".join(lines)


def write_xes(
    directory: Path,
    traces: list[dict],
    filename: str = "synthetic.xes",
) -> Path:
    """Menulis berkas XES sintetis ke direktori tujuan dan mengembalikan path."""
    path = Path(directory) / filename
    path.write_text(build_xes_content(traces), encoding="utf-8")
    return path


def event(
    activity: str,
    timestamp: str,
    lifecycle: str | None = "complete",
    resource: str | None = "User_1",
) -> dict:
    """Helper ringkas untuk membentuk satu event sintetis."""
    return {
        "activity": activity,
        "timestamp": timestamp,
        "lifecycle": lifecycle,
        "resource": resource,
    }
