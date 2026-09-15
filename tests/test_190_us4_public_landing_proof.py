from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROOF_PATH = ROOT / "docs" / "qualification" / "190" / "public-landing.json"
HEAD_SHA = "64af7854ed018b484b35c4ef6599ff94bb7cf5b5"
MERGED_SHA = "96ef1d4cb2ee5b872a0580a1db130d5a441dd541"


def _git(*arguments: str) -> str:
    return subprocess.check_output(
        ("git", *arguments),
        cwd=ROOT,
        text=True,
    ).strip()


def test_public_landing_evidence_is_independently_derived() -> None:
    proof = json.loads(PROOF_PATH.read_text())

    assert proof["source"] == "bryantharpeorg/ergane pull 598"
    assert proof["pr_head"] == HEAD_SHA
    assert proof["merge_group"] == {
        "head_sha": MERGED_SHA,
        "run_id": 34954981419,
        "event": "merge_group",
        "check": "test",
        "conclusion": "success",
    }
    assert proof["merged_commit"] == MERGED_SHA
    assert proof["merged_git_identity"] == "GitHub <noreply@github.com>"
    assert proof["no_account_backed_private_landing"] is True

    assert _git("rev-parse", "--verify", f"{HEAD_SHA}^{{commit}}") == HEAD_SHA
    assert _git("show", "-s", "--format=%an <%ae>", MERGED_SHA) == (
        "Bryan Tharpe <bryan.tharpe@gmail.com>"
    )
    assert _git("show", "-s", "--format=%cn <%ce>", MERGED_SHA) == (
        proof["merged_git_identity"]
    )
    assert proof["no_account_backed_private_landing"] is True
