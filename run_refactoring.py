#!/usr/bin/env python3
"""
run_refactoring.py — Phase 6: LLM refactoring + CI validation.

Takes the top-N items from the Phase 4 LLM ranking, generates a refactoring for
each on its own branch (ai-refactoring/<function>) in the target clone, and
validates it with the CI gate (tests vs. baseline, Radon, Ruff, duplication).

Usage:
    python run_refactoring.py --test-python targets/.venv-requests/Scripts/python
    python run_refactoring.py --dry-run          # show the selected items only
    python run_refactoring.py --select-by heuristic --min-complexity 6 \\
        --test-python python --open-pr --pr-repo you/your-repo

Branches are created locally in the target clone.  Only with --open-pr is a
branch that passed the gate pushed and proposed as a pull request; rejected
branches are never pushed.  refactoring/ci/ai-refactoring-target.yml runs the
whole loop on GitHub Actions (see README).

Outputs:
    data/<repo>_refactoring_results.json
    refactoring/branches/<function>/{patch.diff,result.json}
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import config
from llm.client import make_client
from refactoring.pull_request import PullRequestError, open_pull_request
from refactoring.refactor import baseline_tests, refactor_item, select_items, summarise


def _load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 6 — refactoring + CI validation.")
    parser.add_argument("--repo-name", default=config.DEFAULT_REPO_NAME)
    parser.add_argument("--test-python", default="",
                        help="Interpreter with the target's test dependencies.")
    parser.add_argument("--top-n", type=int, default=config.REFACTOR_TOP_N)
    parser.add_argument("--max-attempts", type=int, default=config.REFACTOR_MAX_ATTEMPTS)
    parser.add_argument("--model", default=config.LLM_MODEL)
    parser.add_argument("--effort", default="high",
                        choices=("low", "medium", "high", "xhigh", "max"),
                        help="Code generation benefits from more effort (default high).")
    parser.add_argument("--select-by", choices=("llm", "heuristic"), default="llm",
                        help="Rank used to pick items: the Phase 4 LLM ranking (default) or the "
                             "context heuristic (needs no LLM ranking).")
    parser.add_argument("--min-complexity", type=int, default=0,
                        help="Skip functions below this cyclomatic complexity; the gate requires "
                             "complexity to drop, so e.g. 6 avoids hopeless CC-1 targets.")
    parser.add_argument("--dry-run", action="store_true", help="Only list the selected items.")
    pr = parser.add_argument_group("pull requests (only for refactorings that pass the gate)")
    pr.add_argument("--open-pr", action="store_true",
                    help="Push each gate-approved branch and open a pull request with gh.")
    pr.add_argument("--pr-repo", default="",
                    help="owner/name of the repository that receives the PRs (required with "
                         "--open-pr; use your own repo or fork, never someone else's upstream).")
    pr.add_argument("--pr-base", default="main", help="Base branch of the PRs (default main).")
    pr.add_argument("--push-remote", default="origin",
                    help="Git remote of the target clone that branches are pushed to.")
    pr.add_argument("--pr-head-owner", default="",
                    help="Owner of --push-remote when it is a fork of --pr-repo.")
    pr.add_argument("--draft", action="store_true", help="Open the PRs as drafts.")
    args = parser.parse_args()
    if args.top_n < 1 or args.max_attempts < 1:
        parser.error("top-n and max-attempts must be positive")
    if args.open_pr and not args.pr_repo:
        parser.error("--open-pr needs --pr-repo owner/name")

    paths = config.dataset_paths(args.repo_name)
    required = ("items", "meta") + (("llm_rankings",) if args.select_by == "llm" else ())
    for key in required:
        if not os.path.isfile(paths[key]):
            hint = "run_prioritisation.py" if key == "llm_rankings" else "run_dataset.py"
            print(f"[error] {paths[key]} not found — run {hint} first.")
            return 1
    items, meta = _load(paths["items"]), _load(paths["meta"])
    rankings = _load(paths["llm_rankings"]) if args.select_by == "llm" else None
    selected = select_items(items, rankings, args.top_n, by=args.select_by,
                            min_complexity=args.min_complexity)

    print(f"\n{'='*60}\n  Refactoring + CI — Phase 6 ({args.repo_name}, "
          f"selected by {args.select_by}, min CC {args.min_complexity})\n{'='*60}")
    for item in selected:
        rec = item["recommendation"]
        print(f"  #{rec['llm_rank']:<3} [{rec['priority']}] {item['id']} (cc={item['complexity']})")
        print(f"        {rec['action'][:150]}")
    if args.dry_run:
        return 0
    if not selected:
        print("[error] Nothing to refactor: no ranked items meet the selection criteria.")
        return 1
    if not args.test_python or not os.path.isfile(args.test_python):
        print("[error] --test-python must point to an interpreter with the target's test deps.")
        return 1

    test_python = os.path.abspath(args.test_python)
    src_root = os.path.dirname(meta["source_subdir"]) or "."
    baseline = baseline_tests(
        os.path.join(config.DATA_DIR, f"{args.repo_name}_test_baseline.json"),
        meta["snapshot_dir"], test_python, src_root, meta["tests_subdir"], meta["snapshot_sha"])
    print(f"[refactor] Baseline: {baseline['passed']} passed, {baseline['failed']} failed "
          f"(pre-existing failures are not counted against patches)")
    if not baseline.get("report_valid") or baseline["returncode"] not in (0, 1) or baseline["passed"] == 0 or baseline["errors"]:
        print("[error] Baseline test suite did not complete reliably. Fix the target test environment first.")
        return 1

    llm = make_client(args.model, args.effort, config.LLM_CACHE_DIR)
    worktree_root = os.path.join(os.path.dirname(meta["git_repo"]), "branches")
    output_root = os.path.join(config.PROJECT_DIR, "refactoring", "branches")
    results = []
    for n, item in enumerate(selected, 1):
        print(f"\n[{n}/{len(selected)}] {item['id']}")
        res = refactor_item(
            item, llm, git_repo=meta["git_repo"], snapshot_sha=meta["snapshot_sha"],
            worktree_root=worktree_root, output_root=output_root, test_python=test_python,
            src_root=src_root, source_subdir=meta["source_subdir"],
            tests_subdir=meta["tests_subdir"], baseline=baseline,
            branch_prefix=config.BRANCH_PREFIX, max_attempts=args.max_attempts)
        verdict = "SUCCESS" if res["success"] else "FAILED"
        print(f"    -> {verdict} on branch {res['branch']}")
        if res["success"] and args.open_pr:
            try:
                res["pull_request"] = open_pull_request(
                    meta["git_repo"], res, repo=args.pr_repo, base=args.pr_base,
                    model=args.model, remote=args.push_remote,
                    head_owner=args.pr_head_owner, draft=args.draft)
                print(f"    -> pull request: {res['pull_request']}")
            except PullRequestError as exc:
                res["pull_request_error"] = str(exc)
                print(f"    -> [warn] could not open a pull request: {exc}")
        elif not res["success"]:
            print("    -> rejected: branch kept locally, original code unchanged")
        results.append(res)

    payload = {"model": args.model, "selected_by": args.select_by,
               "min_complexity": args.min_complexity,
               "baseline": {k: baseline[k] for k in ("passed", "failed")},
               "summary": summarise(results), "results": results}
    with open(paths["refactoring"], "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    s = payload["summary"]
    print(f"\n{'='*60}\n  SUMMARY\n{'='*60}")
    print(f"  Success rate        : {s['succeeded']}/{s['attempted']} = {s['success_rate']:.0%}")
    print(f"  Test pass rate      : {s['test_pass_rate']:.0%}")
    print(f"  Complexity reduction: {s['mean_complexity_reduction_target']} (target fn), "
          f"{s['mean_complexity_reduction_block']} (incl. helpers)")
    print(f"  Ruff delta / dup delta: {s['mean_ruff_delta']} / {s['mean_duplicate_delta']}")
    print(f"  LLM usage           : {llm.usage.summary(args.model)}")
    print(f"  Saved -> {paths['refactoring']}\n  Re-run run_evaluation.py to add these to the report.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
