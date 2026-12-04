
from typing import Any, TypedDict


class AnalysisResult(TypedDict):
    """
    Format standar hasil analisis seluruh latihan BPIC17.
    """

    exercise_code: str
    rule_description: str
    summary: dict[str, Any]
    case_ids: list[str]
    evidence: list[dict[str, Any]]
    per_case: list[dict[str, Any]]


def create_analysis_result(
    exercise_code: str,
    rule_description: str,
    summary: dict,
    case_ids: list,
    evidence: list,
    per_case: list
) -> AnalysisResult:

    return {
        "exercise_code": exercise_code,
        "rule_description": rule_description,
        "summary": summary,
        "case_ids": case_ids,
        "evidence": evidence,
        "per_case": per_case
    }

class DiscoveryResult(TypedDict):
    """Format standar hasil process discovery (Alpha / Inductive Miner)."""

    algorithm: str
    parameters: dict[str, Any]
    net: Any
    im: Any
    fm: Any
    num_cases: int
    num_events: int
    pm4py_version: str
    discovery_seconds: float


def create_discovery_result(
    algorithm: str,
    parameters: dict,
    net: Any,
    im: Any,
    fm: Any,
    num_cases: int,
    num_events: int,
    pm4py_version: str,
    discovery_seconds: float,
) -> DiscoveryResult:
    return {
        "algorithm": algorithm,
        "parameters": parameters,
        "net": net,
        "im": im,
        "fm": fm,
        "num_cases": num_cases,
        "num_events": num_events,
        "pm4py_version": pm4py_version,
        "discovery_seconds": discovery_seconds,
    }