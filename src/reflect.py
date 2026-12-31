"""The self-improvement step: reads how each persona played a round and asks
Claude to diagnose the mismatch against the target band (5-6/8 solved per
persona) and rewrite the creator's own strategy state accordingly. This is
the literal "update itself" step the assignment requires -- the creator is
editing its own prompt fragment and tunable parameters based solely on this
round's feedback, with no human in the loop.
"""
import claude_client

STRATEGY_SCHEMA = {
    "type": "object",
    "properties": {
        "topic_quota": {
            "type": "object",
            "properties": {
                "sports": {"type": "integer"},
                "entertainment": {"type": "integer"},
                "current_affairs": {"type": "integer"},
                "other": {"type": "integer"},
            },
            "required": ["sports", "entertainment", "current_affairs", "other"],
        },
        "clue_directness": {"type": "string"},
        "answer_length_target": {"type": "string"},
        "creator_notes_to_self": {"type": "string"},
        "diagnosis": {"type": "string"},
        "change_note": {"type": "string"},
    },
    "required": ["topic_quota", "clue_directness", "answer_length_target",
                 "creator_notes_to_self", "diagnosis", "change_note"],
}

TARGET_LOW, TARGET_HIGH = 5, 6


def _prompt(strategy, round_results):
    lines = []
    for persona, info in round_results.items():
        lines.append(
            f"- {persona} (own topic: solved its own-topic words easily? "
            f"gave_up={info['gave_up']}): solved {info['solved']}/8. "
            f"Missed: {info['missed_topics']}. Solved: {info['solved_topics']}."
        )
    results_block = "\n".join(lines)

    return f"""You are the creator of a daily news crossword, reflecting on how
round {strategy['round']} went so you can improve the NEXT puzzle. You control
these knobs, all of which get fed verbatim into your own candidate-generation
prompt next round:

- topic_quota: how many of the 8 words come from each topic
- clue_directness: free text describing how literal vs. oblique your clues should be
- answer_length_target: free text describing the target answer length/familiarity mix
- creator_notes_to_self: free text, anything else you want your future self to
  remember or do differently (this is appended directly to your own prompt)

Target: EVERY persona should solve 5 or 6 of the 8 words. Fewer than 5 means
the puzzle was too hard for that persona; more than 6 means it was too easy.
Remember the information asymmetry: a persona gets full articles for its own
topic (so those words should usually be gettable) and only headlines for the
other two topics (so those words are the real difficulty lever -- make them
easier or harder by adjusting how much the clue itself reveals, independent of
which topic the word is in).

This round's results:
{results_block}

Current strategy:
- topic_quota: {strategy['topic_quota']}
- clue_directness: {strategy['clue_directness']}
- answer_length_target: {strategy['answer_length_target']}
- creator_notes_to_self: {strategy['creator_notes_to_self'] or '(none yet)'}

Diagnose concretely why each persona landed where it did (not generic advice --
reference the actual solved/missed counts above), then output an UPDATED
strategy (topic_quota must still sum to 8) that should move every persona
closer to the 5-6 target next round, plus a one-paragraph diagnosis and a
one-sentence summary of what you changed and why."""


def update(strategy, round_results):
    """round_results: {persona: {solved, gave_up, missed_topics, solved_topics}}"""
    out = claude_client.call(
        _prompt(strategy, round_results),
        json_schema=STRATEGY_SCHEMA,
        timeout=180,
    )
    new_strategy = {
        "round": strategy["round"] + 1,
        "topic_quota": out["topic_quota"],
        "clue_directness": out["clue_directness"],
        "answer_length_target": out["answer_length_target"],
        "creator_notes_to_self": out["creator_notes_to_self"],
        "history": strategy.get("history", []) + [{
            "round": strategy["round"],
            "results": round_results,
            "diagnosis": out["diagnosis"],
            "change_note": out["change_note"],
        }],
    }
    return new_strategy, out["diagnosis"], out["change_note"]


def summarize_round(puzzle, plays):
    """Builds the round_results dict reflect.update() expects, from a finished
    puzzle + plays list."""
    words_by_id = {w["id"]: w for w in puzzle["words"]}
    results = {}
    for play in plays:
        solved_ids = set()
        streak = 0
        for a in play["attempts"]:
            w = words_by_id[a["word"]]
            if a["guess"] == w["answer"]:
                solved_ids.add(a["word"])
        missed_ids = [a["word"] for a in play["attempts"] if a["word"] not in solved_ids]
        results[play["persona"]] = {
            "solved": play["words_solved"],
            "gave_up": play["gave_up"],
            "solved_topics": sorted({words_by_id[i]["topic"] for i in solved_ids}),
            "missed_topics": sorted({words_by_id[i]["topic"] for i in missed_ids}),
        }
    return results
