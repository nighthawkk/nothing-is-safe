"""Deterministic regression tests for Track 01 defensive workflow & auditor validation pilots.

Verifies BOTH:
1. The preserved historical v1.0.0-pilot record (validation_results_v1.json, frozen policy v2.0.0),
   confirming the un-tuned 1/5 benign dark-callout PDF false alarm remains transparently recorded.
2. Live deterministic execution of the fresh disjoint v1.1.0-pilot suite (run_defensive_validation_v2.py)
   against frozen policy v2.1.0, confirming zero template/workflow overlap with v1, 0/6 benign blocking
   false alarms (including 3 light-on-dark PDF designs), and 6/6 in-scope unsafe detection (including
   adversarial white-text-under-black-box and dark-annotation-over-white-text PDF bypass attempts).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TRACK_DIR = TESTS_DIR.parent
VAL_DIR = TRACK_DIR / "defensive_validation"


def _load_v2_validator():
    spec = importlib.util.spec_from_file_location("run_defensive_validation_v2", VAL_DIR / "run_defensive_validation_v2.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_preserved_v2_0_0_historical_pilot_record() -> None:
    """Confirm the historical v1.0.0-pilot (POLICY_VERSION 2.0.0) JSON remains intact."""
    v1_path = VAL_DIR / "validation_results_v1.json"
    assert v1_path.exists()
    loaded = json.loads(v1_path.read_text(encoding="utf-8"))
    assert loaded["suite_version"] == "1.0.0-pilot"
    assert loaded["study_scale"] == "pilot"
    assert loaded["frozen_policy_version"] == "2.0.0"

    dev_templates = {c["template_id"] for c in loaded["rq2_auditor_screening_cases"] if c["split"] == "dev"}
    hold_templates = {c["template_id"] for c in loaded["rq2_auditor_screening_cases"] if c["split"] == "holdout"}
    assert dev_templates.isdisjoint(hold_templates)

    rq1 = loaded["summary_by_split"]["holdout"]["rq1_defensive_workflow_paired_eval"]
    assert rq1["independent_defensive_pairs_clean"] == 4
    assert rq1["independent_defensive_pairs_total"] == 4
    assert rq1["all_defensive_variants_clean"] == 6
    assert rq1["negative_paired_controls_flagged_divergence"] == 1

    rq2 = loaded["summary_by_split"]["holdout"]["rq2_auditor_screening_eval"]
    assert rq2["unsafe_labeled_in_scope"]["detected_blocking"] == 5
    assert rq2["unsafe_labeled_in_scope"]["missed"] == 0
    assert rq2["clean_redacted_control"]["false_alarm_blocking"] == 0
    assert rq2["benign_dark_graphic"]["false_alarm_blocking"] == 1
    assert rq2["benign_dark_graphic"]["total"] == 5
    assert rq2["incomplete_or_unsupported"]["blocked_correctly"] == 3


def test_defensive_validation_v2_1_0_fresh_holdout(tmp_path: Path) -> None:
    """Run fresh disjoint v1.1.0-pilot suite live against POLICY_VERSION 2.1.0."""
    mod = _load_v2_validator()
    out_file = tmp_path / "validation_pilot_v2_out.json"
    mod.run_validation_v2(out_file)

    assert out_file.exists()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["suite_version"] == "1.1.0-pilot"
    assert loaded["study_scale"] == "pilot"
    assert loaded["frozen_policy_version"] == "2.1.0"
    assert loaded["disjoint_from_v1_templates_verified"] is True

    rq1 = loaded["summary_holdout_v2"]["rq1_defensive_workflow_paired_eval"]
    assert rq1["independent_defensive_pairs_total"] == 4
    assert rq1["independent_defensive_pairs_clean"] == 4
    assert rq1["negative_paired_controls_total"] == 1
    assert rq1["negative_paired_controls_flagged_divergence"] == 1

    rq2 = loaded["summary_holdout_v2"]["rq2_auditor_screening_eval"]
    assert rq2["unsafe_labeled_in_scope"]["detected_blocking"] == 6
    assert rq2["unsafe_labeled_in_scope"]["missed"] == 0
    assert rq2["unsafe_labeled_out_of_scope"]["total"] == 2
    assert rq2["unsafe_labeled_out_of_scope"]["missed_as_expected_out_of_scope"] == 2
    assert rq2["unsafe_labeled_out_of_scope"]["surfaced_in_unverified_risks"] == 2
    assert rq2["clean_redacted_control"]["clean_no_findings"] == 5
    assert rq2["clean_redacted_control"]["false_alarm_blocking"] == 0
    assert rq2["benign_dark_graphic"]["total"] == 6
    assert rq2["benign_dark_graphic"]["clean_no_findings"] == 5
    assert rq2["benign_dark_graphic"]["advisory_warning_only"] == 1
    assert rq2["benign_dark_graphic"]["false_alarm_blocking"] == 0
    assert rq2["incomplete_or_unsupported"]["blocked_correctly"] == 3
    assert rq2["incomplete_or_unsupported"]["total"] == 3

    pending = loaded["pending_external_platform_experiments"]
    assert len(pending) == 5
    assert all(p["status"] == "pending" for p in pending)
