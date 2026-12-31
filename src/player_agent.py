"""The player agent: simulates three fixed personas solving a finished puzzle.
The LLM decides WHAT a persona would guess given its limited information;
code enforces the EXACT miss-streak/give-up/truncation arithmetic from the
checker, so output is always spec-valid regardless of the model's own
self-assessment. Every call is a fresh, non-resumed invocation -- "no memory
between puzzles" falls out of that for free.
"""
import checker
import claude_client

PERSONAS = {
    "sports_fan": {"topic": "sports", "limit": 3},
    "entertainment_fan": {"topic": "entertainment", "limit": 4},
    "current_affairs_fan": {"topic": "current_affairs", "limit": 6},
}

ATTEMPTS_SCHEMA = {
    "type": "object",
    "properties": {
        "attempts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "word": {"type": "string"},
                    "guess": {"type": "string"},
                },
                "required": ["word", "guess"],
            },
        }
    },
    "required": ["attempts"],
}


def _article_text(url, title):
    try:
        text = claude_client.call(
            f"Fetch the article at this URL and return its full body text, "
            f"plain text only, no commentary: {url}",
            allowed_tools=["WebFetch"],
            timeout=120,
            max_retries=1,
        )
        if text and len(text.strip()) > 40:
            return text.strip()
    except claude_client.ClaudeCallError:
        pass
    return f"(article fetch failed -- all you have is this topic's headline: {title})"


def _build_info_bundle(puzzle, persona_topic):
    """Per word: the crossword clue, plus the full article text if it matches
    the persona's topic. Everyone always gets the clue -- that's the one thing
    every crossword solver has regardless of topic. For OTHER topics we give
    nothing beyond the clue: no article, and critically not even the raw news
    headline, since real headlines routinely contain the answer verbatim
    (unlike the hand-written clue, which the checker already guarantees is
    answer-free). Leaking the raw headline there would make every word
    trivially solvable regardless of topic, defeating the whole persona
    distinction. Words outside the persona's topic also never get a URL in the
    prompt, so the model has no way to go read them even if it wanted to."""
    bundle = []
    for w in puzzle["words"]:
        entry = {
            "id": w["id"],
            "direction": w["direction"],
            "row": w["row"],
            "col": w["col"],
            "length": len(w["answer"]),
            "clue": w["clue"],
        }
        if w["topic"] == persona_topic:
            entry["info_level"] = "full_article"
            entry["article_text"] = _article_text(w["source"]["url"], w["source"]["title"])
        else:
            entry["info_level"] = "clue_only"
        bundle.append(entry)
    return bundle


def _crossing_map(words):
    """id -> list of (position_index_in_this_word, other_id, position_index_in_other_word)
    describing where this word's cells are shared with another word."""
    cells = {}
    for w in words:
        dr, dc = (0, 1) if w["direction"] == "across" else (1, 0)
        r, c = w["row"], w["col"]
        for i in range(len(w["answer"])):
            cells.setdefault((r, c), []).append((w["id"], i))
            r += dr
            c += dc
    crossings = {w["id"]: [] for w in words}
    for (_r, _c), entries in cells.items():
        if len(entries) < 2:
            continue
        for a_id, a_i in entries:
            for b_id, b_i in entries:
                if a_id != b_id:
                    crossings[a_id].append({"position": a_i, "crosses": b_id, "their_position": b_i})
    return crossings


def _prompt(persona_name, persona_topic, info_bundle, crossings):
    own = [w for w in info_bundle if w["info_level"] == "full_article"]
    other = [w for w in info_bundle if w["info_level"] == "clue_only"]
    return f"""You are simulating how a specific kind of crossword solver -- a
"{persona_name}" -- would play today's news crossword. This persona reads full
news articles about {persona_topic} and for every other topic has NOTHING but
the crossword clue itself -- no headline, no article, just the clue, same as
any solver attempting a word outside their usual reading. They have no memory
of any other puzzle and are not especially expert at wordplay -- just a
regular news reader with ordinary general knowledge.

Grid structure (so you know which words share letters with which):
{crossings}

Words you have the FULL ARTICLE for ({persona_topic} topic):
{[{'id': w['id'], 'length': w['length'], 'clue': w['clue'], 'article': w['article_text'][:2000]} for w in own]}

Words you ONLY have the crossword clue for (no article, no headline):
{[{'id': w['id'], 'length': w['length'], 'clue': w['clue']} for w in other]}

Simulate this persona attempting to solve ALL {len(info_bundle)} words, in the
order they realistically would: likely their own-topic words first (where they
have full context and should usually get the right answer), then the
clue-only words, using any letters they've already filled in from solved
crossing words to help narrow down guesses on words they're less sure about.
Reason about each one honestly -- if the clue alone genuinely doesn't give
enough to infer a specific word of the right length, admit uncertainty and
either guess your best plausible word of the correct length or leave the guess
as an empty string. Do not assume they know the answer just because you, the
AI, do -- they only know what's stated above.

Output the ordered list of attempts, one per word (word id + your best guess,
or empty string), for all {len(info_bundle)} words."""


def play(puzzle):
    words_by_id = {w["id"]: w for w in puzzle["words"]}
    crossings = _crossing_map(puzzle["words"])
    plays = []
    for persona_name, cfg in PERSONAS.items():
        info_bundle = _build_info_bundle(puzzle, cfg["topic"])
        result = claude_client.call(
            _prompt(persona_name, cfg["topic"], info_bundle, crossings),
            allowed_tools=[],  # no WebSearch/WebFetch here -- can't go look up answers
            json_schema=ATTEMPTS_SCHEMA,
            timeout=180,
        )
        raw_attempts = result.get("attempts", [])
        ordered = []
        seen_ids = set()
        for a in raw_attempts:
            wid = a.get("word")
            if wid in words_by_id and wid not in seen_ids:
                seen_ids.add(wid)
                ordered.append((wid, (a.get("guess") or "").strip().upper()))
        # make sure every word is represented even if the model dropped one
        for wid in words_by_id:
            if wid not in seen_ids:
                ordered.append((wid, ""))

        attempts, gave_up, words_solved = checker.simulate_play(words_by_id, ordered, cfg["limit"])
        plays.append({
            "persona": persona_name,
            "attempts": attempts,
            "gave_up": gave_up,
            "words_solved": words_solved,
        })
    return plays
