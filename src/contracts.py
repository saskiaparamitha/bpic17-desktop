"""Kontrak data standar lintas modul aplikasi desktop Process Mining (Tahap 1 & 2)."""

from __future__ import annotations

from typing import Any, TypedDict


class AnalysisResult(TypedDict):
    """Format standar hasil analisis atau filter level case."""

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
    per_case: list,
) -> AnalysisResult:
    return {
        "exercise_code": exercise_code,
        "rule_description": rule_description,
        "summary": summary,
        "case_ids": case_ids,
        "evidence": evidence,
        "per_case": per_case,
    }


class FilterRule(TypedDict):
    """Spesifikasi satu aturan filter general-purpose ala Fluxicon Disco."""

    rule_type: str
    label: str
    params: dict[str, Any]


def create_filter_rule(
    rule_type: str,
    label: str,
    params: dict[str, Any],
) -> FilterRule:
    return {
        "rule_type": rule_type,
        "label": label,
        "params": dict(params),
    }


class PreparedLogInfo(TypedDict):
    """
    Kontrak keluaran preprocessing konsisten (Titik Serah-Terima Anggota 1)
    untuk digunakan oleh Filter, Process Map, Statistics, Cases, serta Discovery Tahap 2.
    """

    event_log: Any
    file_name: str
    file_path: str
    total_cases: int
    total_events: int
    original_total_cases: int
    original_total_events: int
    unique_activities: list[str]
    activity_count: int
    unique_lifecycles: list[str]
    primary_resource_attribute: str | None
    attribute_mapping: dict[str, str | None]
    is_subset: bool
    subset_note: str | None
    ordering_rule: str
    environment_info: dict[str, str]


def create_prepared_log_info(
    event_log: Any,
    file_name: str,
    file_path: str,
    total_cases: int,
    total_events: int,
    original_total_cases: int,
    original_total_events: int,
    unique_activities: list[str],
    unique_lifecycles: list[str],
    primary_resource_attribute: str | None,
    attribute_mapping: dict[str, str | None],
    is_subset: bool,
    subset_note: str | None,
    ordering_rule: str,
    environment_info: dict[str, str],
) -> PreparedLogInfo:
    return {
        "event_log": event_log,
        "file_name": file_name,
        "file_path": file_path,
        "total_cases": total_cases,
        "total_events": total_events,
        "original_total_cases": original_total_cases,
        "original_total_events": original_total_events,
        "unique_activities": unique_activities,
        "activity_count": len(unique_activities),
        "unique_lifecycles": unique_lifecycles,
        "primary_resource_attribute": primary_resource_attribute,
        "attribute_mapping": attribute_mapping,
        "is_subset": is_subset,
        "subset_note": subset_note,
        "ordering_rule": ordering_rule,
        "environment_info": environment_info,
    }


class DiscoveryResult(TypedDict, total=False):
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
    is_subset: bool
    subset_note: str | None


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
    is_subset: bool = False,
    subset_note: str | None = None,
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
        "is_subset": is_subset,
        "subset_note": subset_note,
    }


class MetricOutcome(TypedDict, total=False):
    """Hasil satu dimensi evaluasi (soundness atau metrik kualitas) dengan dukungan N/A."""

    status: str
    value: float | bool | None
    display: str
    error_reason: str | None
    details: dict[str, Any]


class ModelEvaluationResult(TypedDict, total=False):
    """Format standar hasil evaluasi Soundness (F11) & Kualitas Model (F12)."""

    algorithm: str
    parameters: dict[str, Any]
    num_cases: int
    num_events: int
    pm4py_version: str
    discovery_seconds: float
    evaluation_seconds: float
    is_subset: bool
    subset_note: str | None
    soundness: MetricOutcome
    fitness: MetricOutcome
    precision: MetricOutcome
    generalization: MetricOutcome
    simplicity: MetricOutcome
    petri_net_summary: dict[str, Any]


def create_model_evaluation_result(
    *,
    algorithm: str,
    parameters: dict[str, Any],
    num_cases: int,
    num_events: int,
    pm4py_version: str,
    discovery_seconds: float,
    evaluation_seconds: float,
    is_subset: bool,
    subset_note: str | None,
    soundness: MetricOutcome,
    fitness: MetricOutcome,
    precision: MetricOutcome,
    generalization: MetricOutcome,
    simplicity: MetricOutcome,
    petri_net_summary: dict[str, Any],
) -> ModelEvaluationResult:
    return {
        "algorithm": algorithm,
        "parameters": dict(parameters),
        "num_cases": num_cases,
        "num_events": num_events,
        "pm4py_version": pm4py_version,
        "discovery_seconds": discovery_seconds,
        "evaluation_seconds": evaluation_seconds,
        "is_subset": is_subset,
        "subset_note": subset_note,
        "soundness": soundness,
        "fitness": fitness,
        "precision": precision,
        "generalization": generalization,
        "simplicity": simplicity,
        "petri_net_summary": petri_net_summary,
    }
