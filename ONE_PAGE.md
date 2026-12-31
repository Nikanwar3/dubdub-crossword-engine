# One page: key choices, what I rejected, what the creator learned

> Draft — written from the actual training/final run data once the pipeline
> completed. Please read this over and put it in your own words before
> sending; the assignment specifically wants your personal reflection, and
> this is meant as a strong first draft, not a final answer.

## Key choices

- **LLM backend: the Claude Code CLI (`claude -p`), not a bare API key.**
  Every creator/player/reflection call is a fresh, non-resumed headless
  invocation with a scoped tool allowlist (`WebSearch`+`WebFetch` for the
  creator, `WebFetch`-only and no search for the player, nothing for
  reflection). This meant no separate API key or billing setup, real live
  news access out of the box, and "no memory between puzzles" for the player
  came for free from never using `--continue`/`--resume`.
- **Code does bookkeeping, the LLM does judgment.** The checker is exact and
  mechanical (grid run-detection, miss-streak arithmetic). Rather than trust
  the LLM to self-report `words_solved`/`gave_up` correctly, the player
  agent asks the LLM only for an ordered list of guesses given its limited
  information, and code applies the checker's own streak/truncation rule
  verbatim to produce the final field values. Likewise, the grid builder is
  pure deterministic backtracking, not an LLM asked to "lay out a grid" --
  that's a constraint-satisfaction problem code is much better at than a
  language model.
- **Self-improvement as reflection over a small legible strategy state, not
  fine-tuning.** `state/creator_strategy.json` holds topic quotas, a
  clue-directness knob, an answer-length target, and free-text notes the
  creator rewrites about itself. After every training round, one more LLM
  call reads the round's per-persona solved counts and rewrites that file.
  There's no training data or gradient signal available at test time --
  one round of play per update -- so a reflection/prompt-rewriting loop
  (closer to "Reflexion"-style self-critique than RL) was the right fit,
  and it keeps every change inspectable in plain English in
  `improvement_log.md`.

## What I rejected

- **GDELT's free news API** for date-specific news discovery: rate-limited
  aggressively from this network and only returns article metadata, not
  full text -- would have needed a second scraping/extraction pipeline for
  the player's "full article" reads. Claude's own `WebSearch`/`WebFetch`
  handles discovery and full-text reads in the same call.
- **Trusting the LLM's own `gave_up`/`words_solved` self-report.** Early on
  this seemed like less code, but it risks silent drift from the checker's
  exact arithmetic on a spec this mechanical -- moved that logic into
  `checker.py`/`simulate_play` instead.
- **Brute-force grid placement** (scanning every row/col for every word):
  worked on paper but the search space was too unguided to reliably find a
  valid 8-word layout even when one definitely existed (verified by
  replaying the sample puzzle's own known-valid placements through the
  validator). Switched to deriving candidate positions only from actual
  shared letters with already-placed words -- the standard
  crossword-construction technique -- which also fixed a subtler bug: a
  fixed longest-first placement order can't find layouts that require a
  different placement sequence, so the search needed to freely choose
  *which* remaining word to place next, not just *where*.
- **Asking the creator for 18 candidate words per round.** This is more than
  `grid_builder` needs (it's reliable even at exactly 8), and on at least one
  training day the extra searching/fetching work pushed the call past a
  6-minute timeout three rounds in a row with zero candidates returned,
  stalling the pipeline. Dropped the ask to 12 -- still comfortable slack for
  the grid search, noticeably less work per call -- and that date cleared on
  the very next attempt. Also stopped stacking `claude_client`'s own internal
  retries on top of the creator's own per-round retry loop, since retrying
  the identical slow call three times before giving up was mostly just
  tripling the wait without adding real variation.

## What the creator learned / whether it improved

Full per-round diagnosis and change, in the creator's own words, is in
`improvement_log.md`. The words-solved-per-persona trajectory across all 8
rounds (5 training + 3 held-out final; target band is 5-6/8):

| Round | Date | sports_fan | entertainment_fan | current_affairs_fan |
|---|---|---|---|---|
| train-1 | Dec 10 | 7 | 8 | 8 |
| train-2 | Dec 13 | 5 | **0 (gave up)** | 4 |
| train-3 | Dec 16 | 8 | 8 | 8 |
| train-4 | Dec 19 | 7 | 7 | 7 |
| train-5 | Dec 22 | 4 | 6 | 6 |
| final-1 | Dec 26 | 7 | 7 | 7 |
| final-2 | Dec 28 | 5 | 8 | 7 |
| final-3 | Dec 30 | 8 | 6 | 4 |

It did not improve smoothly, and I think that's more informative than if it
had. Round 1 ran too easy everywhere, so the creator correctly diagnosed that
its off-topic clues were leaking the headline-only information gap and
tightened both clue obliqueness and answer obscurity at once -- which
overcorrected hard in round 2 (entertainment_fan collapsed to 0/8 and gave
up, missing even its own full-article topic, because the *answers* had
become too obscure, not because the clues were too oblique). The creator
caught that distinction on its own -- it separated "clue wording" from
"answer choice" as two different knobs with different symptoms, which is not
a trivial inference from a single aggregate solved-count number -- and
walked back obscurity for round 3, which promptly overshot back to an 8/8
ceiling. By round 4-5 it had converged on a real pattern: own-topic
directness, once set, never needed to change again across the whole run; the
only two levers that ever needed adjusting were off-topic obliqueness and
answer obscurity, and it learned to diagnose which one was at fault by
checking *whether the persona with full-article access on their own topic
still missed the word* (obscurity problem) *or only missed off-topic words*
(clue-directness problem). Round 5 landed at distance 1 from the target band
(only sports_fan one word under), the tightest of the whole run.

The held-out final rounds didn't repeat that tight convergence -- they
average about one word off-target per persona rather than landing dead in
the band -- which is the honest result of evaluating on news the creator had
never tuned against, with no further self-editing allowed. No give-ups and
no collapses, though, which round 2 shows was a real failure mode the system
is now past. I'd call the improvement real but partial: the creator learned
a correct, generalizable diagnostic rule (distinguish clue-wording misses
from answer-obscurity misses by checking who missed what), not just a set of
settings overfit to the 5 training days.

## Where the player is unlike a real person

- It decides its entire attempt sequence in one shot (one LLM call reasoning
  through all 8 words), rather than truly solving sequentially in real time
  with the chance to come back to a word later after a different one reveals
  a useful crossing letter mid-session.
- No fatigue, distraction, typos, or mood -- it's exactly as careful on word
  8 as word 1, and never mis-enters a correct guess.
- No real-world life context: it doesn't recognize a name because it saw it
  trending on social media last week, only because of what's explicitly in
  the prompt (clue + crossing letters + article/headline).
- The miss-streak "give up" threshold is a hard, deterministic cutoff;
  a real solver's patience is fuzzier and state-dependent (how many they've
  already gotten, how interested they are, time of day).
- All three personas use the same underlying model and reasoning style --
  real readers of different sections of a newspaper don't just differ in
  which articles they read, they differ in vocabulary, puzzle-solving
  experience, and inferential style too.
