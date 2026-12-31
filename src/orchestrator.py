"""Glues creator_agent, player_agent, and reflect together into the full
self-improvement loop. `run_training` is THE one command for the 5 required
rounds; `run_final` is the 3-day held-out evaluation run (no further
self-editing after training ends).
"""
import argparse
import json
import os
import subprocess
import sys

import checker
import claude_client
import creator_agent
import player_agent
import reflect
import state

RETRYABLE = (RuntimeError, claude_client.ClaudeCallError)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK_SCRIPT = os.path.join(ROOT, "check_puzzle.py")

TRAINING_DATES = ["2026-12-10", "2026-12-13", "2026-12-16", "2026-12-19", "2026-12-22"]
FINAL_DATES = ["2026-12-26", "2026-12-28", "2026-12-30"]


def _run_real_checker(path):
    """Runs the actual provided check_puzzle.py as the ground-truth gate."""
    proc = subprocess.run([sys.executable, CHECK_SCRIPT, path], capture_output=True, text=True)
    return proc.returncode == 0, proc.stdout + proc.stderr


def run_round(puzzle_id, news_date, strategy, out_path, max_build_attempts=4):
    """Any transient agent failure (a slow news search timing out, a flaky
    call) is caught and retried as a fresh attempt rather than crashing the
    whole multi-round run -- only exhausting all attempts is fatal."""
    last_errs = None
    for attempt in range(max_build_attempts):
        try:
            puzzle, build_diag = creator_agent.build_puzzle(puzzle_id, news_date, strategy)

            # puzzle has no "plays" key yet, so checker.check() only validates
            # the grid/words portion here (see the `if "plays" in p` guard in
            # checker.py)
            pre_errs = checker.check(puzzle)
            if pre_errs:
                last_errs = pre_errs
                continue

            puzzle["plays"] = player_agent.play(puzzle)
        except RETRYABLE as e:
            last_errs = [str(e)]
            print(f"[round {puzzle_id}] attempt {attempt + 1} failed: {e}")
            continue

        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(puzzle, f, indent=2)

        ok, output = _run_real_checker(out_path)
        if ok:
            print(f"[round {puzzle_id}] PASS (build attempt {attempt + 1}, {build_diag})")
            return puzzle
        last_errs = [output]
        print(f"[round {puzzle_id}] attempt {attempt + 1} failed checker:\n{output}")

    raise RuntimeError(f"round {puzzle_id} ({news_date}) failed after {max_build_attempts} attempts: {last_errs}")


def _reflect_with_retry(strategy, round_results, max_attempts=3):
    last_err = None
    for _ in range(max_attempts):
        try:
            return reflect.update(strategy, round_results)
        except claude_client.ClaudeCallError as e:
            last_err = e
            print(f"  [reflect] attempt failed, retrying: {e}")
    raise RuntimeError(f"reflect.update failed after {max_attempts} attempts: {last_err}")


def run_training(rounds=5):
    """One command for all 5 rounds. Auto-resumes: a round whose output file
    already exists on disk (e.g. after a prior crash) is skipped rather than
    re-run, and the strategy state already reflects every completed round, so
    re-invoking this after an interruption picks up exactly where it left off
    with no manual intervention."""
    strategy = state.load_strategy()
    for i, news_date in enumerate(TRAINING_DATES[:rounds], start=1):
        puzzle_id = f"train-{i}"
        out_path = os.path.join(ROOT, "runs", "training", f"round_{i}.json")

        if os.path.exists(out_path) and strategy["round"] >= i:
            print(f"\n=== Training round {i}/{rounds} — {news_date} === (already done, skipping)")
            continue

        print(f"\n=== Training round {i}/{rounds} — {news_date} ===")

        puzzle = run_round(puzzle_id, news_date, strategy, out_path)

        round_results = reflect.summarize_round(puzzle, puzzle["plays"])
        for persona, r in round_results.items():
            print(f"  {persona}: solved {r['solved']}/8, gave_up={r['gave_up']}")

        strategy, diagnosis, change_note = _reflect_with_retry(strategy, round_results)
        state.save_strategy(strategy)
        state.append_log(
            round_num=i,
            news_date=news_date,
            solved_by_persona={p: r["solved"] for p, r in round_results.items()},
            gave_up_by_persona={p: r["gave_up"] for p, r in round_results.items()},
            diagnosis=diagnosis,
            change_note=change_note,
        )
        print(f"  Diagnosis: {diagnosis}")
        print(f"  Change: {change_note}")

    print("\nTraining complete.")


def run_final():
    strategy = state.load_strategy()
    for i, news_date in enumerate(FINAL_DATES, start=1):
        puzzle_id = f"final-{i}"
        out_path = os.path.join(ROOT, "runs", "final", f"{puzzle_id}.json")
        if os.path.exists(out_path):
            print(f"\n=== Final round {i}/3 — {news_date} === (already done, skipping)")
            continue
        print(f"\n=== Final round {i}/3 — {news_date} ===")
        puzzle = run_round(puzzle_id, news_date, strategy, out_path)
        round_results = reflect.summarize_round(puzzle, puzzle["plays"])
        for persona, r in round_results.items():
            print(f"  {persona}: solved {r['solved']}/8, gave_up={r['gave_up']}")
    print("\nFinal run complete.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["train", "final"], required=True)
    ap.add_argument("--rounds", type=int, default=5)
    args = ap.parse_args()
    if args.mode == "train":
        run_training(args.rounds)
    else:
        run_final()
