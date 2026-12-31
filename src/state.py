"""Loads/saves the creator's evolving strategy state, and appends entries to
the human-readable improvement log. This file IS the creator's "self" --
reflect.py rewrites it after every training round with zero manual editing.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(ROOT, "state", "creator_strategy.json")
LOG_PATH = os.path.join(ROOT, "improvement_log.md")

DEFAULT_STRATEGY = {
    "round": 0,
    "topic_quota": {"sports": 2, "entertainment": 3, "current_affairs": 3, "other": 0},
    "clue_directness": "moderate: a clear paraphrase of the news fact, solvable by "
                        "someone who only read the headline plus one or two crossing letters",
    "answer_length_target": "4-7 letters, a mix of common nouns and proper nouns",
    "creator_notes_to_self": "",
    "history": [],
}


def load_strategy():
    if not os.path.exists(STATE_PATH):
        return dict(DEFAULT_STRATEGY)
    with open(STATE_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_strategy(strategy):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(strategy, f, indent=2)
        f.write("\n")


def append_log(round_num, news_date, solved_by_persona, gave_up_by_persona, diagnosis, change_note):
    os.makedirs(os.path.dirname(LOG_PATH) or ".", exist_ok=True)
    is_new = not os.path.exists(LOG_PATH)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        if is_new:
            f.write("# Improvement log\n\n"
                    "Auto-written by `reflect.py` after every training round. "
                    "Target: each persona solves 5-6 of 8 words.\n\n")
        f.write(f"## Round {round_num} — {news_date}\n\n")
        f.write("| Persona | Solved | Gave up |\n|---|---|---|\n")
        for persona in ("sports_fan", "entertainment_fan", "current_affairs_fan"):
            f.write(f"| {persona} | {solved_by_persona.get(persona, '-')}/8 "
                    f"| {gave_up_by_persona.get(persona, '-')} |\n")
        f.write(f"\n**Diagnosis:** {diagnosis}\n\n**Change made:** {change_note}\n\n---\n\n")
