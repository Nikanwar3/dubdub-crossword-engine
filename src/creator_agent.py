"""The self-improving creator agent: turns one day's real news into a
checker-valid 9x9 / 8-word crossword puzzle (without `plays`, which
player_agent fills in afterwards).
"""
import re

import claude_client
import grid_builder

CANDIDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "clue": {"type": "string"},
                    "topic": {
                        "type": "string",
                        "enum": ["sports", "entertainment", "current_affairs", "other"],
                    },
                    "source": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "url": {"type": "string"},
                            "published_date": {"type": "string"},
                        },
                        "required": ["title", "url", "published_date"],
                    },
                },
                "required": ["answer", "clue", "topic", "source"],
            },
        }
    },
    "required": ["candidates"],
}

# 12 gives grid_builder enough slack to find a connected 8-word layout
# (confirmed reliable even at exactly 8) while requiring meaningfully fewer
# searches/fetches than 18, which was pushing some days' calls past timeout.
CANDIDATE_COUNT = 12


def _prompt(news_date, strategy):
    quotas = strategy["topic_quota"]
    return f"""You are building the news source pool for a daily news crossword puzzle.

Search the web for REAL news published specifically on {news_date} (not before,
not after). Find distinct, clearly-reported stories across these topics, aiming
roughly for this many words per topic (soft targets, not hard caps):
- sports: {quotas.get('sports', 2)}
- entertainment: {quotas.get('entertainment', 3)}
- current_affairs: {quotas.get('current_affairs', 3)} (politics, business, or tech)
- other: {quotas.get('other', 0)} (anything else notable, e.g. science/weather)

For each story, produce ONE crossword answer: a single English word or tight
proper noun, 3 to 9 letters, A-Z only (no spaces, hyphens, or punctuation),
capturing a concrete noun from the story (a name, place, object, or event
term) -- not an abstract adjective. Write one crossword clue per answer:
a short, punchy, specific-enough-to-be-interesting description of that day's
actual news, phrased so it does NOT contain the answer word itself anywhere
in it (not even as a substring).

{strategy.get('creator_notes_to_self', '')}

Clue style target: {strategy.get('clue_directness', 'moderate')}.
Answer style target: {strategy.get('answer_length_target', '4-7 letters, a mix of common nouns and proper nouns')}.

Produce at least {CANDIDATE_COUNT} candidates in total, with varied answer
lengths (several short 3-5 letter answers and several longer 6-9 letter ones --
this matters for fitting them into a crossword grid later). Every source must
be a real, fetchable article URL with its real published date, which must
equal {news_date} exactly.

Output only the structured candidate list."""


def _clean_answer(raw):
    return re.sub(r"[^A-Z]", "", raw.upper())


def generate_candidates(news_date, strategy):
    # max_retries=0: build_puzzle already retries across several candidate
    # rounds on any failure, so stacking claude_client's own internal retries
    # on top just multiplies the wait on a day whose search is genuinely slow
    # without adding any real diversity (same prompt, same likely outcome).
    result = claude_client.call(
        _prompt(news_date, strategy),
        allowed_tools=["WebSearch", "WebFetch"],
        json_schema=CANDIDATE_SCHEMA,
        timeout=360,
        max_retries=0,
    )
    candidates = []
    seen = set()
    for c in result.get("candidates", []):
        answer = _clean_answer(c.get("answer", ""))
        if len(answer) < 3 or len(answer) > 9:
            continue
        if answer in seen:
            continue
        clue = c.get("clue", "").strip()
        if not clue or answer.lower() in re.sub(r"[^a-z]", "", clue.lower()):
            continue
        source = c.get("source") or {}
        url = source.get("url", "")
        if not url.startswith("http"):
            continue
        if source.get("published_date") != news_date:
            continue
        topic = c.get("topic")
        if topic not in ("sports", "entertainment", "current_affairs", "other"):
            continue
        seen.add(answer)
        candidates.append({
            "answer": answer,
            "clue": clue,
            "topic": topic,
            "source": {
                "title": source.get("title", ""),
                "url": url,
                "published_date": news_date,
            },
        })
    return candidates


def build_puzzle(puzzle_id, news_date, strategy, max_candidate_rounds=4):
    """Returns (puzzle_dict_without_plays, diagnostics) or raises RuntimeError."""
    all_candidates = []
    seen_answers = set()
    last_grid_result = None

    for round_i in range(max_candidate_rounds):
        try:
            fresh = generate_candidates(news_date, strategy)
        except claude_client.ClaudeCallError as e:
            # Transient failure (e.g. a slow news search timing out) shouldn't
            # kill the whole run -- just treat this candidate round as empty
            # and let the loop try again.
            print(f"  [creator_agent] candidate round {round_i + 1} failed: {e}")
            continue
        for c in fresh:
            if c["answer"] not in seen_answers:
                seen_answers.add(c["answer"])
                all_candidates.append(c)

        if len(all_candidates) < 8:
            continue

        last_grid_result = grid_builder.build(all_candidates, target_count=8, rng_seed=round_i)
        if last_grid_result is not None:
            grid, words = last_grid_result
            puzzle = {
                "puzzle_id": puzzle_id,
                "news_date": news_date,
                "grid": grid,
                "words": words,
            }
            return puzzle, {"candidate_rounds": round_i + 1, "pool_size": len(all_candidates)}

    raise RuntimeError(
        f"creator_agent: could not build a valid grid for {news_date} after "
        f"{max_candidate_rounds} candidate rounds (pool size {len(all_candidates)})"
    )
