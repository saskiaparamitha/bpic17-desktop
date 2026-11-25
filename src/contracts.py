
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
