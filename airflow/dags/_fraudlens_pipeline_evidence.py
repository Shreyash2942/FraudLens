"""Reject incomplete, failed, or unrelated child evidence before declaring pipeline success."""

TRANSFORMATION_STAGES = {"parse_preflight", "bronze", "silver", "gold", "kpi"}
VALIDATION_CHECKS = {
    "preflight_parse", "bronze_tag_test", "silver_tag_test", "gold_tag_test", "kpi_tag_test",
    "quality_critical_gate_test", "governance_critical_gate_test", "contract_critical_gate_test",
    "audit_traceability_gate_test", "contract_metadata_validator", "contract_alignment_validator",
    "failure_policy_validator",
}


def require_matching_child(child, *, dag_id, run_id, logical_date, conf):
    if (child.get("dag_id") != dag_id or child.get("run_id") != run_id
            or child.get("logical_date") != logical_date or child.get("conf") != conf):
        raise ValueError("Existing child belongs to a different execution context")


def require_complete_pipeline(stages, *, run_id, batch_id, profile, logical_date, datasets):
    """A successful process or summary label alone cannot prove a complete local run."""
    expected = {"ingestion", "transformation", "validation"}
    if set(stages) != expected:
        raise ValueError("Pipeline evidence must contain all three child summaries")
    for stage, summary in stages.items():
        identity = {"run_id": run_id + "__" + stage, "batch_id": batch_id,
                    "run_profile": profile, "execution_date_utc": logical_date,
                    "run_status": "SUCCESS"}
        if not isinstance(summary, dict) or any(summary.get(k) != v for k, v in identity.items()):
            raise ValueError("Missing, unsuccessful, or mismatched " + stage + " evidence")
    rows = stages["ingestion"].get("dataset_status", [])
    if len(rows) != len(datasets) or {r.get("dataset") for r in rows} != set(datasets):
        raise ValueError("Ingestion evidence must cover every governed dataset exactly once")
    if any(r.get("status") != "success" or r.get("executed") is not True
           or r.get("batch_id") != batch_id or type(r.get("row_count")) is not int
           or r["row_count"] <= 0 for r in rows):
        raise ValueError("Ingestion evidence lacks verified persisted rows")
    for stage, field, key, names in (
        ("transformation", "stage_status", "stage", TRANSFORMATION_STAGES),
        ("validation", "check_status", "check_name", VALIDATION_CHECKS),
    ):
        rows = stages[stage].get(field, [])
        if len(rows) != len(names) or {r.get(key) for r in rows} != names:
            raise ValueError("Incomplete " + stage + " evidence")
        if any(r.get("status") != "success" or type(r.get("exit_code")) is not int
               or r["exit_code"] != 0 for r in rows):
            raise ValueError("Unsuccessful " + stage + " evidence")
