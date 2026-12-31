# Self-improving news crossword engine

Built for the dubdub AI Engineer Intern (Content Engine) assignment: a
creator agent that turns one day's real news into a 9x9/8-word crossword, a
player agent that simulates three fixed reader personas solving it, and a
closed-loop self-improvement cycle where the creator reads how each persona
played and rewrites its own strategy before the next puzzle -- no human in
the loop between rounds.

## How it works

- **LLM backend:** the headless Claude Code CLI (`claude -p`), not a separate
  Anthropic API key. Every agent call is a fresh, non-resumed subprocess
  invocation (see `src/claude_client.py`), which is also what gives the
  player its "no memory between puzzles" property for free.
- **Creator agent** (`src/creator_agent.py`): one `claude -p` call with
  `WebSearch`/`WebFetch` enabled searches that day's real news and proposes
  ~18 candidate `{answer, clue, topic, source}` entries, steered by the
  creator's current strategy (topic quotas, a clue-directness knob, an
  answer-length target, and free-text notes it writes to itself).
- **Grid builder** (`src/grid_builder.py`): pure deterministic code, no LLM.
  Backtracking crossword constructor that picks 8 of those candidates and
  places them in a connected 9x9 grid. Its acceptance test at every single
  placement *is* the checker's own run-detection algorithm (ported into
  `src/checker.py`), so accidental adjacent/parallel words -- the classic
  crossword-construction bug -- are caught the instant they'd appear, never
  after the fact.
- **Player agent** (`src/player_agent.py`): one `claude -p` call per persona.
  Each persona gets the full article text for words in its own topic and
  only the headline for everything else (other-topic source URLs are never
  even included in the prompt, and `WebSearch` is disabled for the player, so
  it has no way to go look up an answer). The LLM decides *what* a persona
  would guess; code enforces the *exact* miss-streak/give-up/truncation
  arithmetic ported from `check_puzzle.py`, so the output is always
  checker-valid regardless of the model's own arithmetic.
- **Self-improvement** (`src/reflect.py` + `state/creator_strategy.json`):
  after each training round, one more `claude -p` call is given the round's
  per-persona solved counts and told to diagnose the mismatch against the
  5-6/8 target band and rewrite the strategy file -- including its own
  prompt fragment (`creator_notes_to_self`). This is the literal "update
  itself" step: an evolving, legible policy over clue-writing and quota
  parameters, rewritten by the creator's own reasoning each round, not a
  hand-tuned or gradient-trained model.

## Repo layout

```
check_puzzle.py            the provided checker, copied in verbatim
sample_puzzle.json          the provided sample
src/
  claude_client.py           headless `claude -p` wrapper
  checker.py                  ported grid/run-detection + scoring logic
  grid_builder.py               candidate words -> valid connected 9x9 grid
  creator_agent.py                news -> candidate clues -> grid -> puzzle
  player_agent.py                   3 personas play a finished puzzle
  reflect.py                          round results -> updated strategy + log entry
  state.py                             load/save strategy + append log
  orchestrator.py                       ties it all together; CLI entrypoint
state/creator_strategy.json           the creator's evolving "self"
runs/training/round_1.json ... round_5.json
runs/final/final-1.json, final-2.json, final-3.json
improvement_log.md                    auto-written, one entry per training round
ONE_PAGE.md                            key choices / reflection (see note inside)
run_training.sh                         the one command for the 5 training rounds
run_final.sh                             the 3-day held-out final run
```

## Steps to run it

Requirements: Python 3 (standard library only -- no pip installs), and the
`claude` CLI installed and authenticated (`claude auth`) under an account
with Claude Code access.

```bash
./run_training.sh   # runs all 5 self-improvement rounds, updates state/creator_strategy.json
./run_final.sh       # runs the 3-day held-out evaluation with the trained strategy
python3 check_puzzle.py runs/final/final-1.json runs/final/final-2.json runs/final/final-3.json
```

Each round is validated against the real `check_puzzle.py` before being
accepted (with bounded automatic retries on failure), so anything that lands
in `runs/` has already passed.
