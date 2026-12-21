"""Deterministic regression test for the Track 01 defensive workflow & auditor pilot suite."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TRACK_DIR = TESTS_DIR.parent
VAL_DIR = TRACK_DIR / "defensive_validation"


def _load_validator():
    spec = importlib.util.spec_from_file_location("run_defensive_validation", VAL_DIR / "run_defensive_validation.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_defensive_validation_pilot_protocol_and_outcomes(tmp_path: Path) -> None:
    mod = _load_validator()
    out_file = tmp_path / "validation_pilot_out.json"
    res = mod.run_validation(out_file)

    assert out_file.exists()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["study_scale"] == "pilot"
    assert loaded["frozen_policy_version"] == "2.0.0"

    # Verify strict dev vs holdout separation by entire template and workflow
    dev_templates = {c["template_id"] for c in loaded["rq2_auditor_screening_cases"] if c["split"] == "dev"}
    hold_templates = {c["template_id"] for c in loaded["rq2_auditor_screening_cases"] if c["split"] == "holdout"}
    assert dev_templates.isdisjoint(hold_templates)

    dev_workflows = {p["workflow_id"] for p in loaded["rq1_paired_workflow_cases"] if p["split"] == "dev"}
    hold_workflows = {p["workflow_id"] for p in loaded["rq1_paired_workflow_cases"] if p["split"] == "holdout"}
    assert dev_workflows.isdisjoint(hold_workflows)

    # RQ1: Paired workflow outcomes
    rq1 = loaded["summary_by_split"]["holdout"]["rq1_defensive_workflow_paired_eval"]
    assert rq1["independent_defensive_pairs_total"] == 4
    assert rq1["independent_defensive_pairs_clean"] == 4
    assert rq1["all_defensive_variants_total"] == 6
    assert rq1["all_defensive_variants_clean"] == 6
    assert rq1["negative_paired_controls_total"] == 1
    assert rq1["negative_paired_controls_flagged_divergence"] == 1

    # Verify repeated variants are marked non-independent
    non_indep = [p for p in loaded["rq1_paired_workflow_cases"] if not p["is_independent_unit"]]
    assert len(non_indep) == 2

    # RQ2: Frozen policy v2.0.0 holdout screening outcomes (honest un-tuned counts)
    rq2 = loaded["summary_by_split"]["holdout"]["rq2_auditor_screening_eval"]
    assert rq2["unsafe_labeled_in_scope"]["detected_blocking"] == 5
    assert rq2["unsafe_labeled_in_scope"]["missed"] == 0
    assert rq2["unsafe_labeled_out_of_scope"]["total"] == 2
    assert rq2["unsafe_labeled_out_of_scope"]["missed_as_expected_out_of_scope"] == 2
    assert rq2["unsafe_labeled_out_of_scope"]["surfaced_in_unverified_risks"] == 2
    assert rq2["clean_redacted_control"]["clean_no_findings"] == 6
    assert rq2["clean_redacted_control"]["false_alarm_blocking"] == 0
    assert rq2["benign_dark_graphic"]["total"] == 5
    assert rq2["benign_dark_graphic"]["clean_no_findings"] == 3
    assert rq2["benign_dark_graphic"]["advisory_warning_only"] == 1
    assert rq2["benign_dark_graphic"]["false_alarm_blocking"] == 1
    assert rq2["incomplete_or_unsupported"]["blocked_correctly"] == 3
    assert rq2["incomplete_or_unsupported"]["total"] == 3

    # External proprietary platform experiments must remain explicitly pending
    pending = loaded["pending_external_platform_experiments"]
    assert len(pending) == 5
    assert all(p["status"] == "pending" for p in pending)
