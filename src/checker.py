"""Pure-python port of check_puzzle.py's grid/run-detection + scoring logic,
importable so grid_builder and player_agent can reuse the exact same rules
mid-search instead of round-tripping through a subprocess."""
import re
from datetime import date

SIZE, WORDS = 9, 8
LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
TOPICS = {"sports", "entertainment", "current_affairs", "other"}


def at(grid, r, c):
    return grid[r][c] if 0 <= r < SIZE and 0 <= c < SIZE else "#"


def find_runs(grid):
    """Mirrors check_puzzle.py exactly: returns {id: (direction, row1, col1, answer)}."""
    runs, n = {}, 0
    for r in range(SIZE):
        for c in range(SIZE):
            if at(grid, r, c) == "#":
                continue
            starts = []
            for d, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(grid, r - dr, c - dc) == "#" and at(grid, r + dr, c + dc) != "#":
                    w, y, x = "", r, c
                    while at(grid, y, x) != "#":
                        w += at(grid, y, x)
                        y += dr
                        x += dc
                    starts.append((d, w))
            if starts:
                n += 1
                for d, w in starts:
                    runs[f"{n}{d[0].upper()}"] = (d, r + 1, c + 1, w)
    return runs


def connected_cells(grid):
    cells = {(r, c) for r in range(SIZE) for c in range(SIZE) if grid[r][c] != "#"}
    if not cells:
        return cells, cells
    seen, todo = set(), list(cells)[:1]
    while todo:
        r, c = todo.pop()
        if (r, c) in seen or (r, c) not in cells:
            continue
        seen.add((r, c))
        todo += [(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)]
    return seen, cells


def check(p):
    """Same return contract as check_puzzle.py's check(): a list of error strings."""
    e = []
    g = p["grid"]
    if len(g) != SIZE or any(len(r) != SIZE or not re.fullmatch(r"[A-Z#]+", r) for r in g):
        return ["grid must be 9 strings of 9 characters, A-Z or #"]
    runs = find_runs(g)
    words = {w["id"]: w for w in p["words"]}
    if len(p["words"]) != WORDS or len(words) != WORDS:
        e.append(f"need exactly {WORDS} words with unique ids")
    if len({w["answer"] for w in p["words"]}) != len(p["words"]):
        e.append("duplicate answer")
    listed = {k: (w["direction"], w["row"], w["col"], w["answer"]) for k, w in words.items()}
    for k in runs.keys() | listed.keys():
        if runs.get(k) != listed.get(k):
            e.append(f"{k}: grid has {runs.get(k)}, words has {listed.get(k)}")
    seen, cells = connected_cells(g)
    if seen != cells:
        e.append("words are not all connected")
    date.fromisoformat(p["news_date"])
    if not p["puzzle_id"]:
        e.append("puzzle_id is empty")
    for k, w in words.items():
        if len(w["answer"]) < 3:
            e.append(f"{k}: answer shorter than 3 letters")
        if w["topic"] not in TOPICS:
            e.append(f"{k}: unknown topic")
        if w["answer"].lower() in re.sub(r"[^a-z]", "", w["clue"].lower()):
            e.append(f"{k}: clue contains the answer")
        s = w["source"]
        if not s["url"].startswith("http"):
            e.append(f"{k}: bad source url")
        if s["published_date"] != p["news_date"]:
            e.append(f"{k}: source is not from news_date")
    if "plays" in p:
        if sorted(x["persona"] for x in p["plays"]) != sorted(LIMIT):
            e.append("need one play per persona")
        for x in p["plays"]:
            who, streak, solved = x["persona"], 0, set()
            if who not in LIMIT:
                continue
            for a in x["attempts"]:
                if a["word"] not in words:
                    e.append(f"{who}: unknown word {a['word']}")
                    continue
                if streak >= LIMIT[who]:
                    e.append(f"{who}: kept playing after giving up")
                    break
                if a["guess"] == words[a["word"]]["answer"]:
                    solved.add(a["word"])
                    streak = 0
                else:
                    streak += 1
            if x["gave_up"] != (streak >= LIMIT[who]):
                e.append(f"{who}: gave_up does not match attempts")
            if x["words_solved"] != len(solved):
                e.append(f"{who}: words_solved should be {len(solved)}")
    return e


def simulate_play(words_by_id, ordered_guesses, limit):
    """Given an ordered list of (word_id, guess) a persona would attempt, apply the
    exact miss-streak/give-up/truncation rule from check_puzzle.py and return a
    checker-valid (attempts, gave_up, words_solved) triple."""
    attempts, streak, solved = [], 0, set()
    for word_id, guess in ordered_guesses:
        if streak >= limit:
            break
        attempts.append({"word": word_id, "guess": guess})
        if guess == words_by_id[word_id]["answer"]:
            solved.add(word_id)
            streak = 0
        else:
            streak += 1
    gave_up = streak >= limit
    return attempts, gave_up, len(solved)
