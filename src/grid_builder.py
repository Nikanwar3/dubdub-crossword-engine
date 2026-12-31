"""Builds a valid 9x9, 8-word, fully-connected crossword grid from a pool of
candidate (answer, clue, topic, source) dicts, using the checker's own
run-detection algorithm as the acceptance test at every step. This guarantees
no accidental adjacent-parallel words can ever sneak into the final grid.
"""
import random

from checker import SIZE, at, find_runs

MAX_WORDS = 8


class _Placement:
    __slots__ = ("cand", "direction", "row", "col")

    def __init__(self, cand, direction, row, col):
        self.cand = cand
        self.direction = direction
        self.row = row
        self.col = col

    def cells(self):
        dr, dc = (0, 1) if self.direction == "across" else (1, 0)
        r, c = self.row, self.col
        out = []
        for ch in self.cand["answer"]:
            out.append((r, c, ch))
            r += dr
            c += dc
        return out


def _blank_grid():
    return [["#"] * SIZE for _ in range(SIZE)]


def _grid_to_strings(grid):
    return ["".join(row) for row in grid]


def _seed_positions(word, rng):
    """All (direction, row, col) where `word` could legally start, bounds-only.
    Only used to place the very first word of a layout."""
    positions = []
    L = len(word)
    if L <= SIZE:
        for r in range(SIZE):
            for c in range(SIZE - L + 1):
                positions.append(("across", r, c))
        for r in range(SIZE - L + 1):
            for c in range(SIZE):
                positions.append(("down", r, c))
    rng.shuffle(positions)
    return positions


def _crossing_positions(word, placed, rng):
    """Positions for `word` derived from actual shared letters with already-placed
    words (the standard crossword-construction technique): for each placed word P
    and each pair of matching letters, compute the unique perpendicular position
    that would make them cross. Vastly smaller and more targeted than a brute-force
    bounding-box scan, and guarantees the result touches the existing structure."""
    seen = set()
    positions = []
    for pl in placed:
        p_answer = pl.cand["answer"]
        if pl.direction == "across":
            # word must run "down" to cross an across word
            for i, wch in enumerate(word):
                for j, pch in enumerate(p_answer):
                    if wch != pch:
                        continue
                    row, col = pl.row - i, pl.col + j
                    key = ("down", row, col)
                    if key not in seen:
                        seen.add(key)
                        positions.append(key)
        else:
            # pl.direction == "down" -> word must run "across" to cross it
            for i, wch in enumerate(word):
                for j, pch in enumerate(p_answer):
                    if wch != pch:
                        continue
                    row, col = pl.row + j, pl.col - i
                    key = ("across", row, col)
                    if key not in seen:
                        seen.add(key)
                        positions.append(key)
    rng.shuffle(positions)
    return positions


def _try_place(grid, placed, cand, direction, row, col):
    """Attempt to place `cand` at (direction,row,col). Returns a new grid (list of
    list) on success, or None. Validates: bounds, letter-match on crossings,
    run-boundary blanks before/after, and that the run-detection algorithm finds
    exactly len(placed)+1 runs matching exactly our placed words (no stray runs)."""
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    L = len(cand["answer"])
    end_r, end_c = row + dr * (L - 1), col + dc * (L - 1)
    if not (0 <= end_r < SIZE and 0 <= end_c < SIZE):
        return None

    # before/after cells (in-line) must be blank or off-grid
    before_r, before_c = row - dr, col - dc
    after_r, after_c = end_r + dr, end_c + dc
    if at(_grid_to_strings(grid), before_r, before_c) != "#":
        return None
    if at(_grid_to_strings(grid), after_r, after_c) != "#":
        return None

    new_grid = [row_[:] for row_ in grid]
    r, c = row, col
    for ch in cand["answer"]:
        existing = new_grid[r][c]
        if existing != "#" and existing != ch:
            return None
        new_grid[r][c] = ch
        r += dr
        c += dc

    # Acceptance test: exact run-detection agreement, no stray runs.
    grid_strs = _grid_to_strings(new_grid)
    runs = find_runs(grid_strs)

    # Every detected run's (direction,row+1,col+1,answer) must equal one of our
    # intended placements (word-for-word), and the counts must match exactly.
    intended = set()
    for pl in placed + [_Placement(cand, direction, row, col)]:
        intended.add((pl.direction, pl.row + 1, pl.col + 1, pl.cand["answer"]))
    found = set(runs.values())
    if found != intended:
        return None

    return new_grid


def _finalize(placed, grid):
    """Assign crossword numbering/ids via the real checker algorithm and emit
    the `words` list."""
    grid_strs = _grid_to_strings(grid)
    runs = find_runs(grid_strs)
    # runs: {id: (direction, row1, col1, answer)} -- map back to our placements
    by_pos = {(pl.direction, pl.row + 1, pl.col + 1, pl.cand["answer"]): pl for pl in placed}
    words = []
    for wid, (direction, row1, col1, answer) in runs.items():
        pl = by_pos[(direction, row1, col1, answer)]
        c = pl.cand
        words.append(
            {
                "id": wid,
                "direction": direction,
                "row": row1,
                "col": col1,
                "answer": answer,
                "clue": c["clue"],
                "topic": c["topic"],
                "source": c["source"],
            }
        )
    words.sort(key=lambda w: (int(w["id"][:-1]), w["id"][-1]))
    return grid_strs, words


def build(candidates, target_count=MAX_WORDS, attempts_per_restart=4000, restarts=40, rng_seed=None):
    """candidates: list of dicts with answer/clue/topic/source, answers already
    uppercased A-Z, len>=3, deduped. Returns (grid_strings, words) or None if no
    valid layout found within the attempt budget."""
    rng = random.Random(rng_seed)
    pool = [c for c in candidates if len(c["answer"]) >= 3 and len(c["answer"]) <= SIZE]
    # de-dup by answer, keep first occurrence
    seen_answers = set()
    deduped = []
    for c in pool:
        if c["answer"] in seen_answers:
            continue
        seen_answers.add(c["answer"])
        deduped.append(c)
    pool = deduped
    if len(pool) < target_count:
        return None

    for _restart in range(restarts):
        shuffled_pool = pool[:]
        rng.shuffle(shuffled_pool)
        result = _search(shuffled_pool, target_count, rng, budget=[attempts_per_restart])
        if result is not None:
            placed, grid = result
            return _finalize(placed, grid)
    return None


def _search(pool, target_count, rng, budget):
    """True backtracking search: at every step, freely choose BOTH which of the
    remaining candidates to place next AND where, rather than committing to a
    fixed placement order up front. This matters because a valid crossing
    arrangement often requires a specific placement order (word C must go down
    before word B can cross it) that a fixed longest-first sequence won't
    discover — skipping a candidate when it doesn't fit yet must mean "try it
    again later", not "never place it"."""
    grid = _blank_grid()
    placed = []
    remaining = list(pool)

    def rec():
        if budget[0] <= 0:
            return None
        if len(placed) == target_count:
            return (placed[:], [r[:] for r in grid])
        if not remaining:
            return None
        budget[0] -= 1

        candidate_order = remaining[:]
        rng.shuffle(candidate_order)
        for cand in candidate_order:
            if not placed:
                positions = _seed_positions(cand["answer"], rng)[:60]
            else:
                positions = _crossing_positions(cand["answer"], placed, rng)

            for direction, row, col in positions:
                new_grid = _try_place(grid, placed, cand, direction, row, col)
                if new_grid is not None:
                    placed.append(_Placement(cand, direction, row, col))
                    remaining.remove(cand)
                    saved_grid = [r[:] for r in grid]
                    for r in range(SIZE):
                        grid[r] = new_grid[r][:]

                    res = rec()
                    if res is not None:
                        return res

                    placed.pop()
                    remaining.append(cand)
                    for r in range(SIZE):
                        grid[r] = saved_grid[r][:]
                if budget[0] <= 0:
                    return None
        return None

    return rec()
