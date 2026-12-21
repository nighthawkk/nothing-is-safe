"""Reproducibility, historical immutability, offline link, and deliberate ledger-mutation tests."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TRACK_DIR = TESTS_DIR.parent
REPO_ROOT = TRACK_DIR.parent
BENCH_DIR = TRACK_DIR / "benchmarks"
LEDGER_PATH = BENCH_DIR / "claim_ledger.json"
VERIFIER_PATH = BENCH_DIR / "verify_claim_ledger.py"
PROVENANCE_PATH = BENCH_DIR / "PROVENANCE_INDEX.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_claim_ledger_passes_on_checked_in_files() -> None:
    proc = subprocess.run(
        [sys.executable, str(VERIFIER_PATH)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"verify_claim_ledger failed:\n{proc.stdout}\n{proc.stderr}"
    assert "OK: verified" in proc.stdout


def test_claim_ledger_rejects_deliberately_mutated_counts(tmp_path: Path) -> None:
    """Prove verify_claim_ledger.py fails loudly when a count in a temporary copy is altered."""
    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))

    # Mutation 1: alter width-oracle candidate count (28 -> 27) in P5-WIDTH-WIN-AND-01
    mut1 = json.loads(json.dumps(ledger))
    for claim in mut1["claims"]:
        if claim["claim_id"] == "P5-WIDTH-WIN-AND-01":
            claim["numerator"] = 27
            claim["verified_value"]["tol_0_matches"] = 27
    mut1_path = tmp_path / "mutated_width_ledger.json"
    mut1_path.write_text(json.dumps(mut1, indent=2), encoding="utf-8")

    proc1 = subprocess.run(
        [sys.executable, str(VERIFIER_PATH), "--ledger", str(mut1_path), "--skip-prose"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc1.returncode != 0, "Expected ledger verifier to reject mutated candidate count 28 -> 27"
    assert "P5-WIDTH-WIN-AND-01" in proc1.stderr

    # Mutation 2: alter total device captures (15 -> 14) in P5-CAPTURES-SUMMARY-01
    mut2 = json.loads(json.dumps(ledger))
    for claim in mut2["claims"]:
        if claim["claim_id"] == "P5-CAPTURES-SUMMARY-01":
            claim["denominator"] = 14
            claim["verified_value"]["total_captures"] = 14
    mut2_path = tmp_path / "mutated_captures_ledger.json"
    mut2_path.write_text(json.dumps(mut2, indent=2), encoding="utf-8")

    proc2 = subprocess.run(
        [sys.executable, str(VERIFIER_PATH), "--ledger", str(mut2_path), "--skip-prose"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc2.returncode != 0, "Expected ledger verifier to reject mutated capture count 15 -> 14"
    assert "P5-CAPTURES-SUMMARY-01" in proc2.stderr


def test_historical_evidence_files_remain_unchanged() -> None:
    """Confirm v1.0.1-track01 benchmark JSONs and all 15 manual device captures match recorded SHA-256s."""
    prov = json.loads(PROVENANCE_PATH.read_text(encoding="utf-8"))
    manifest = prov["immutable_historical_sha256"]
    assert len(manifest) == 18, "Expected 3 historical JSON files + 15 manual device captures"
    for rel, expected_sha in manifest.items():
        path = REPO_ROOT / rel
        assert path.exists(), f"Missing immutable historical evidence file: {rel}"
        actual_sha = _sha256(path)
        assert actual_sha == expected_sha, f"Historical evidence altered! {rel}: {actual_sha} != {expected_sha}"


def test_provenance_index_targets_exist() -> None:
    prov = json.loads(PROVENANCE_PATH.read_text(encoding="utf-8"))
    artifacts = prov["artifacts"]
    ids = {a["artifact_id"] for a in artifacts}
    for req in ("Table I", "Table X", "Table XIII", "Figure 1", "Figure 8", "Table XIV (Defensive Validation Pilot, v1.0.0-pilot)"):
        assert req in ids, f"Missing {req} in PROVENANCE_INDEX.json"
    # Verify manual collection flag on Table X
    tab_x = next(a for a in artifacts if a["artifact_id"] == "Table X")
    assert tab_x["manual_collection"] is True

    for art in artifacts:
        for inp in art["input_records"]:
            rel = inp.split("#", 1)[0]
            if rel.endswith("*"):
                continue
            assert (REPO_ROOT / rel).exists(), f"Provenance input missing for {art['artifact_id']}: {rel}"
        for outp in art["output_locations"]:
            assert (REPO_ROOT / outp).exists(), f"Provenance output missing for {art['artifact_id']}: {outp}"


def test_offline_local_links_in_docs_paper_and_demo() -> None:
    """Validate all local relative links and figure references offline without network calls."""
    md_files = [
        REPO_ROOT / "README.md",
        TRACK_DIR / "README.md",
        TRACK_DIR / "RELEASE_NOTES_CANDIDATE.md",
        TRACK_DIR / "paper" / "paper.md",
        TRACK_DIR / "paper" / "MATH_CORRECTIONS.md",
        TRACK_DIR / "benchmarks" / "PROVENANCE_INDEX.md",
        TRACK_DIR / "auditor" / "REPORTING_CONTRACT.md",
        TRACK_DIR / "defensive_validation" / "PROTOCOL.md",
    ]
    link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for raw_target in link_re.findall(text):
            target = raw_target.strip().split()[0]
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            rel = target.split("#", 1)[0]
            if not rel:
                continue
            resolved = (md.parent / rel).resolve()
            assert resolved.exists(), f"Broken local markdown link {target!r} in {md.relative_to(REPO_ROOT)}"

    # Check LaTeX \includegraphics paths
    tex_path = TRACK_DIR / "paper" / "paper.tex"
    tex_text = tex_path.read_text(encoding="utf-8")
    for img_rel in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex_text):
        assert (tex_path.parent / img_rel).exists(), f"Missing LaTeX figure: {img_rel}"

    # Check demo/index.html relative href/src attributes (accounting for Pages _site staging of ./paper.pdf)
    demo_html = (TRACK_DIR / "demo" / "index.html").read_text(encoding="utf-8")
    for attr_val in re.findall(r'(?:href|src)="([^"]+)"', demo_html):
        if attr_val.startswith(("http://", "https://", "data:", "#", "mailto:")):
            continue
        if attr_val in ("./paper.pdf", "./paper_anonymous.pdf"):
            # Staged into _site root by .github/workflows/pages.yml from 01-visual-redaction/paper/
            assert (TRACK_DIR / "paper" / Path(attr_val).name).exists(), f"Missing Pages PDF target for {attr_val}"
        else:
            assert (TRACK_DIR / "demo" / attr_val).exists(), f"Broken local demo asset: {attr_val}"
