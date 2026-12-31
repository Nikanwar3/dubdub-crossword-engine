# Improvement log

Auto-written by `reflect.py` after every training round. Target: each persona solves 5-6 of 8 words.

## Round 1 — 2026-12-10

| Persona | Solved | Gave up |
|---|---|---|
| sports_fan | 7/8 | False |
| entertainment_fan | 8/8 | False |
| current_affairs_fan | 8/8 | False |

**Diagnosis:** The puzzle ran too easy across the board: entertainment_fan and current_affairs_fan solved 8/8, and sports_fan solved 7/8 — all at or above the >6 "too easy" ceiling. The single miss (sports_fan on a current_affairs word) is the only evidence of real difficulty, and it's weak since both other personas solved all current_affairs words without trouble, so it looks like clue-level noise rather than a category pattern. This indicates topic_quota (sports:2/entertainment:3/current_affairs:3) isn't the problem — no persona was under 5. The real issue is clue_directness: "clear paraphrase solvable with headline + 1-2 crossing letters" is explicitly designed to let headline-only readers succeed, which collapses the intended information asymmetry between own-topic (full article) and off-topic (headline-only) knowledge. Shorter, common-noun-heavy answers (4-7 letters) also gave crossing letters outsized power to confirm guesses regardless of topic knowledge.

**Change made:** Everyone solved too many words (7-8/8), so I made off-topic clues more oblique (to restore the headline-only difficulty lever) and shifted answers toward longer, less-guessable proper nouns, while leaving topic_quota unchanged since no quota imbalance was evident.

---

## Round 2 — 2026-12-13

| Persona | Solved | Gave up |
|---|---|---|
| sports_fan | 5/8 | False |
| entertainment_fan | 0/8 | True |
| current_affairs_fan | 4/8 | False |

**Diagnosis:** Round 1 overcorrected by tightening both clue_directness and answer_length_target simultaneously. entertainment_fan went 0/8 and gave up, missing even their own-topic entertainment words despite full article access — this means the obscure-proper-noun skew (not clue wording) made answers unrecoverable, and giving up early likely cascaded into zero cross-solving of other categories too. current_affairs_fan (4/8) also missed some of their own current_affairs words, confirming the obscurity problem repeats across personas rather than being noise. sports_fan (5/8) landed in-band, with misses confined to off-topic words (entertainment fully missed, current_affairs partial) — showing off-topic obliqueness is roughly working as intended and shouldn't be pushed further. The dominant fix needed is reducing answer obscurity, especially for own-topic words, not further tuning directness.

**Change made:** Reduced the obscure-proper-noun skew in answer_length_target and made own-topic clues more directly solvable, since obscure answers (not off-topic clue phrasing) caused entertainment_fan's 0/8 collapse and current_affairs_fan's own-topic misses, while leaving topic_quota and the working off-topic obliqueness unchanged.

---

## Round 3 — 2026-12-16

| Persona | Solved | Gave up |
|---|---|---|
| sports_fan | 8/8 | False |
| entertainment_fan | 8/8 | False |
| current_affairs_fan | 8/8 | False |

**Diagnosis:** All three personas solved 8/8, a complete ceiling effect with no differentiation: last round's fix for round 1's failures (direct own-topic clues, off-topic clues softened with a recognizable anchor, mostly common answers) removed too much difficulty overall. Own-topic directness is confirmed working. Off-topic words, meant to be the difficulty lever, became solvable from clue text alone via the anchor, and answer obscurity was capped too low to create friction. No topic was starved, so quota is not the problem.

**Change made:** Tightened off-topic clue obliqueness (2-3 crossing letters required instead of a recognizable anchor) and reintroduced modest answer obscurity (2-3 of 8 vs 1 of 8), because last round's simultaneous easing of both knobs produced an 8/8 ceiling for every persona with no remaining difficulty to differentiate solvers.

---

## Round 4 — 2026-12-19

| Persona | Solved | Gave up |
|---|---|---|
| sports_fan | 7/8 | False |
| entertainment_fan | 7/8 | False |
| current_affairs_fan | 7/8 | False |

**Diagnosis:** All three personas plateaued at 7/8 — above the 5-6 target — and each missed the identical entertainment word, which is a different failure mode than topic-based difficulty calibration: it signals that specific answer (likely one of this round's newly-allowed obscure proper nouns) was too obscure even for entertainment_fan, who had full-article context and a direct clue; meanwhile the shared 7/8 ceiling across all personas shows the off-topic obliqueness increase from last round helped but wasn't aggressive enough to bring anyone down into the target range.

**Change made:** Pushed off-topic clue obliqueness one more notch (3-4 crossing letters required) while capping obscure answers at 2 and barring them from stacking within one topic, to break the persistent 7-8/8 ceiling without reintroducing an own-topic miss like round 3's.

---

## Round 5 — 2026-12-22

| Persona | Solved | Gave up |
|---|---|---|
| sports_fan | 4/8 | False |
| entertainment_fan | 6/8 | False |
| current_affairs_fan | 6/8 | False |

**Diagnosis:** Entertainment_fan (6/8) and current_affairs_fan (6/8) landed right in the target window, but sports_fan cratered to 4/8. Neither of the other two personas solved any sports word either (both list 'sports' as missed, absent from solved), meaning 0/2 sports answers were solved by anyone, including sports_fan with full-article access to their own topic. This matches the established diagnostic rule: when every persona misses the same words, it's an obscurity problem with those specific answers, not an off-topic-obliqueness calibration issue. Sports' quota of 2 gives zero redundancy, so if an obscure answer landed there it wiped out 50-100% of sports' solvability for everyone, including the own-topic solver whose directness advantage can't compensate for genuine obscurity. Entertainment and current_affairs performed exactly as intended, so off-topic obliqueness should hold steady, not be pushed further.

**Change made:** Banned obscure/proper-noun answers from the sports topic group (quota 2, no redundancy) while leaving own-topic directness and off-topic obliqueness unchanged, since the sports failure was an obscurity-placement error, not a calibration issue.

---

