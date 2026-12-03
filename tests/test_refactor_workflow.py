"""Selection, pull-request step and their guards for the automated refactoring loop."""

import subprocess

import pytest

from refactoring.pull_request import PullRequestError, open_pull_request, pr_body, pr_title
from refactoring.refactor import select_items


def _item(i, cc, static=1.0, commits=0):
    return {"id": f"pkg/m.py::f{i}", "function": f"f{i}", "file": "pkg/m.py", "complexity": cc,
            "loc": 10 * cc, "static_score": static, "func_commits": commits, "callers": 0,
            "defect_commits": 0, "func_fix_commits": 0, "recent_commits": 0,
            "test_coverage": 50.0, "function_coverage": 50.0, "coverage_known": True}


ITEMS = [_item(1, 1, static=9.0, commits=9), _item(2, 8, static=6.0, commits=3),
         _item(3, 12, static=7.0, commits=1), _item(4, 4, static=2.0)]


def test_heuristic_selection_skips_functions_whose_complexity_cannot_drop_enough():
    chosen = select_items(ITEMS, None, top_n=5, by="heuristic", min_complexity=6)
    assert {c["id"] for c in chosen} == {"pkg/m.py::f2", "pkg/m.py::f3"}
    rec = chosen[0]["recommendation"]
    assert rec["selected_by"] == "context_heuristic" and rec["llm_rank"] == 1
    assert rec["refactoring_type"] == "extract_method" and chosen[0]["function"] in rec["action"]


def test_llm_selection_respects_min_complexity():
    rankings = [{"id": x["id"], "llm_rank": n, "priority": "HIGH", "action": "a",
                 "refactoring_type": "extract_method"} for n, x in enumerate(ITEMS, 1)]
    chosen = select_items(ITEMS, rankings, top_n=2, by="llm", min_complexity=6)
    assert [c["id"] for c in chosen] == ["pkg/m.py::f2", "pkg/m.py::f3"]
    assert [c["id"] for c in select_items(ITEMS, rankings, top_n=1)] == ["pkg/m.py::f1"]


def _result(success=True):
    after = {"complexity_target": 4, "complexity_block": 7, "ruff_findings": 1,
             "duplicate_lines": 0}
    return {"function": "Session.send", "file": "pkg/sessions.py", "branch": "ai-refactoring/s",
            "success": success, "recommendation": "Extract helpers", "reason": "Ranked #1",
            "before": {"complexity_target": 9, "ruff_findings": 2, "duplicate_lines": 0},
            "after": after, "tests": {"passed": 10, "failed": 0, "errors": 0},
            "attempts": [{"attempt": 1, "explanation": "Split the retry loop.", "after": after}]}


def test_pr_text_carries_the_gate_evidence():
    assert pr_title(_result()) == "refactor(Session.send): reduce cyclomatic complexity 9 -> 4"
    body = pr_body(_result(), "groq/x")
    for text in ("| Cyclomatic complexity (function) | 9 | 4 |", "10 passed, 0 failed",
                 "Split the retry loop.", "Ranked #1", "groq/x", "Review it"):
        assert text in body


def test_rejected_refactorings_are_never_pushed():
    calls = []
    with pytest.raises(PullRequestError):
        open_pull_request("repo", _result(success=False), repo="me/r", base="main",
                          model="m", run=lambda *a, **k: calls.append(a))
    assert calls == []


def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


def test_gate_approved_branch_is_pushed_and_proposed(tmp_path):
    remote, clone = tmp_path / "remote.git", tmp_path / "clone"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    bot = ("-c", "user.name=t", "-c", "user.email=t@t")
    (clone / "a.py").write_text("x = 1\n")
    _git(clone, "add", "a.py")
    _git(clone, *bot, "commit", "-q", "-m", "init")
    _git(clone, "branch", "ai-refactoring/s")
    _git(clone, "remote", "add", "origin", str(remote))

    seen = {}

    def runner(cmd, **kwargs):
        if cmd[0] == "gh":
            seen["gh"], seen["body"] = cmd, kwargs["input"]
            return subprocess.CompletedProcess(cmd, 0, "https://github.com/me/r/pull/7\n", "")
        return subprocess.run(cmd, **kwargs)

    url = open_pull_request(str(clone), _result(), repo="me/r", base="main", model="m",
                            head_owner="fork-owner", draft=True, run=runner)
    assert url == "https://github.com/me/r/pull/7"
    pushed = subprocess.run(["git", "-C", str(remote), "branch", "--list", "ai-refactoring/s"],
                            capture_output=True, text=True).stdout
    assert "ai-refactoring/s" in pushed
    gh = seen["gh"]
    assert gh[gh.index("--repo") + 1] == "me/r" and gh[gh.index("--base") + 1] == "main"
    assert gh[gh.index("--head") + 1] == "fork-owner:ai-refactoring/s" and "--draft" in gh
    assert "Validation gate: passed" in seen["body"]
