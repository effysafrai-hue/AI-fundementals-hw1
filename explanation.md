`# HW1 – Explanations, step by step

---

## Step 3 – Independent validator (local only, not submitted)

### What it is
`HW1_python/tests_local.py` contains a small simulator, `Sim`, and a function

```python
validate(game, plan) -> (ok, message)
```

that replays a plan on the **raw input dict** turn by turn and says whether it is legal.
It is never imported by `ex1.py` and is not submitted.

### Why we need it
1. **The graders replay every plan.** An illegal plan scores 0 for that problem, even if it is short.
   Being optimal is worthless if the plan breaks a rule.
2. **A search algorithm trusts its model blindly.** A* finds the optimal path *in the transition system
   we built* (tutorial 1: states + successor function + goal test). If the successor function has a bug
   (wrong damage turn, off-by-one cooldown), A* will happily return an "optimal" plan for the wrong game.
   Testing A* against itself can never reveal that. We need a second, independent opinion.
3. **Ground truth for later steps.** From Step 4 on, every plan A* returns is passed through `validate`.

### Why it must be *independent*
If the validator reused `ex1`'s tables, a bug in those tables would appear in both and the two would agree
on the wrong answer. So the validator is written directly from the PDF wording, with a deliberately
**different representation** for every rule:

| Rule | `ex1` (the model) | Validator |
|---|---|---|
| Position | int `r * W + c` | tuple `(r, c)` |
| Time | `phase = t mod P` | absolute turn number `t` |
| Villain position | precomputed cycle list `path + path[-2:0:-1]` | `villain_at(path, t)`: index bounced back and forth |
| Damage | sparse dict `dmg[phase]` | counts villains on the tile after turn `t` |
| Cooldown | counter per cache, decremented each turn | stores the turn of the last refill; legal iff `turn >= last + cooldown + 1` (PDF wording) |
| Swing legality | precomputed swing list per cell | walks tile by tile at replay time |

The turn order follows the PDF exactly:

```
1. read the action
2. apply it (swing cost / refill with cap)      -> if finish: game ends, no damage
3. villains move  (positions at turn t)
4. damage from end-of-turn position; fluid must be >= 0
```

The validator is also **stricter about format** than the model needs to be: actions must be tuples,
swing targets must be `(r, c)` tuples (not lists), and no action may follow `("finish",)`.

### How it is tested (two parts)

**Part A – the validator tests itself** (`test_step3_validator`):
hand-made plans with a known answer.
- Legal: problem 1, `swing x4 + finish`, ends with fluid 6.
- Illegal: diagonal swing, swing longer than `R`, swing off the map, swing over `I`, finish not on `D`,
  no finish at the end, action after finish, list instead of tuple.
- The PDF numbers: `9 - 1 - 5 = 3`, `2 + 4 - 3 = 3`, cooldown 2 (blocked at turns 2 and 3, usable at 4),
  fluid exactly 0 legal, the villain walk `A B C B A B`.

**Part B – cross-check model vs validator** (`test_step3_crosscheck`):
for each of the 12 `non_comp_problems`, 100 random walks of up to 30 turns through the **model**.
At every visited state, *every candidate action* (wait, refill, finish, swings of length 1..R+1 in
all 4 directions, including illegal ones) is tried in both:

```
legal in ex1   <=>   legal in validator
and, when legal: same position and same fluid afterwards
```

This compares thousands of transitions, including the illegal ones, which hand tests rarely cover.
Refills are chosen with a 30% bias so that cooldowns are actually exercised.
The seed is fixed (`12345`) so a failure is reproducible.

### One intended difference: standing on `D`
On `D` the model generates **only** `("finish",)`, while the real game also allows waiting or swinging there.
This is a safe pruning, not a bug: if you are on `D` at turn `t`, finishing now gives a plan of length `t + 1`,
and any plan that leaves or waits finishes later. So no optimal plan ever does anything other than finish on `D`.
The cross-check skips the non-finish actions on `D` and only asserts that the model indeed does not generate them.

### Run

```
cd HW1_python
py tests_local.py
```

Expected: the Step 1 and Step 2 lines, then

```
step 3 (validator self-test): all checks passed
  problem  1:  ... comparisons, no mismatch
  ...
  problem 12:  ... comparisons, no mismatch
step 3 (cross-check model vs validator): ... comparisons, all agree
```

If a `MISMATCH` assertion fires, it prints the action, what each side said, the model state and the turn,
which is enough to find which of the two misreads the rules (then we re-read the PDF to decide).

---

## Step 4 – A* with a trivial heuristic (the baseline)

### What it is
Two pieces of code in `ex1.py`:

1. `h(node)` – the simplest admissible heuristic:
   ```
   h = 0   if the state is finished (pos == -1)
   h = 1   otherwise
   ```
2. `astar_search(problem, heuristic)` – our own A* with `heapq`
   (the course's `best_first_graph_search` is an empty stub and `utils.PriorityQueue` is slow).

### Why start with a trivial heuristic
A* is **optimal whenever h is admissible** (lecture ai03/ai04: h never overestimates the true remaining cost).
`h = 1` is obviously admissible: any unfinished state still needs at least the `finish` turn.
With such a weak h, A* behaves almost like uniform-cost search (= BFS here, since every action costs 1),
so it is slow but **certainly correct**. Its plan lengths become our **ground truth**: every stronger heuristic
later (Step 5, 6) must produce exactly the same lengths. If it doesn't, the new heuristic is inadmissible.

It is also consistent: for every edge `s -> s'`, `h(s) <= 1 + h(s')` (1 <= 1 + 0 or 1 <= 1 + 1).

### The algorithm (tutorial 2, adapted)

```
g(root) = 0, f = g + h
push root
best_g = {root.state: 0}
loop:
    pop the node with the smallest f (ties: see decision below)
    if node.g > best_g[node.state]:   skip            # stale entry, a better path was found later
    if goal_test(node.state):         return node     # goal test on POP, not on generation
    for (action, s2) in successors(node.state):
        g2 = node.g + 1
        if g2 < best_g.get(s2, inf):
            best_g[s2] = g2
            push Node(s2, node, action, g2) with f = g2 + h
heap empty -> return None                             # no solution
```

Key points and why:

| Point | Why |
|---|---|
| **Goal test when popping**, not when generating | A goal generated now may have a larger g than another goal reachable later. Only when it is popped with the smallest f is it guaranteed optimal (lecture: A* optimality proof). |
| **`best_g` per state** (graph search, duplicate detection) | Same state reached by many paths (e.g. wait-wait vs. swing-back-and-forth). Without it the search explodes and, on unsolvable problems, never terminates. Our state space is finite (D2), so with duplicate detection the heap must eventually empty -> `None`. |
| **Re-open if a better g is found** | Required for correctness with a non-consistent heuristic. Our h is consistent, so it never actually happens now, but later heuristics might not be; this keeps the engine safe for them. |
| **Skip stale entries on pop** | `heapq` has no "decrease key". Instead we push a new entry and ignore the old one when it comes out. |
| **Use `problem._successors` directly** | One call gives both action and next state. `actions` + `result` would compute every successor twice. |
| **Return a `search.Node`** | `check.py` checks `isinstance(s, search.Node)` and reads the plan with `node.path()`. |
| **`h(root) == inf` -> return `None`** | Not relevant for `h = 1`, but Step 6 uses `inf` to mean "provably unsolvable". |

### Heap entry and the counter
Python compares tuples element by element. If two entries had equal f and equal tie-break value,
Python would then compare the `Node`s themselves (`Node.__lt__` compares states – works, but slow and meaningless).
So each entry gets a unique increasing **counter** before the node:
```
(f, tie_break_key, counter, node)
```

### Decision point: tie-breaking among equal f
Many nodes have the same f. Which one to pop first does **not** affect optimality
(any order among equal-f nodes still returns an optimal plan) but it affects **how many nodes are expanded**.

| Option | Key | Effect |
|---|---|---|
| **A. Prefer larger g** (deeper first) | `-g` | Among equal f, the node closer to the goal (by h) is preferred. Typically reaches a goal with f = optimum quickly instead of expanding the whole f-layer. Standard choice. |
| B. FIFO (older first) | only the counter | Simplest. Expands most of the last f-layer before the goal. |
| C. Larger g, then more fluid | `(-g, -fluid)` | Like A, plus prefers states with more web fluid, which are more likely to be able to finish. Small extra cost per push. |

With `h = 1` the difference is small (f = g + 1 almost everywhere). It starts to matter with the BFS heuristic (Step 5).
Recommendation: **A**, possibly upgraded to C later if measurements show it helps (it does not change results).

### What we measure (the test)
`test_step4` in `tests_local.py` runs every `non_comp_problem`:
- the plan length, time and number of expanded nodes,
- every plan through `validate` (Step 3) – must be legal and end with `("finish",)`,
- known values: problem 1 = 5 turns, problem 2 = no solution, problem 3 = 5 turns.

The printed lengths become the **ground-truth table** for Steps 5–8.

---

## Step 5 – Heuristic H1: swing-graph BFS

### What it is
Once, in the constructor, compute for every cell `x`:

```
d(x) = minimum number of swings from x to D, ignoring web fluid, villains and caches
```

and then

```
h(state) = 0           if finished (pos == -1)
h(state) = d(pos) + 1  otherwise          (+1 = the mandatory finish turn)
h(state) = inf         if D cannot be reached from pos at all
```

`h` itself becomes a single list lookup.

### Why: the relaxation (lecture ai04)
A heuristic is the exact solution of an **easier problem** obtained by dropping rules.
Here we drop:
- the web-fluid constraint (swings cost nothing),
- villains (they only remove fluid, so they vanish with it),
- caches (they only add fluid), and therefore also `wait` and `refill`.

What is left: "move between cells along legal swings; how few swings reach D?".
That is a shortest path in an unweighted graph, solved exactly by **BFS**.

**Admissible:** in the real game the only action that changes position is a swing, and each swing moves
along exactly one edge of this graph. So any real plan from `pos` contains at least `d(pos)` swings, plus
one `finish`. Waits and refills only add turns. So `h <= true remaining turns`.

**Consistent:** for a swing `u -> v`: `d(u) <= 1 + d(v)` (BFS property), so `h(u) <= 1 + h(v)`.
For wait / refill the position does not change, so `h` stays the same and `h(s) <= 1 + h(s')` holds.
Consistent means A* never needs to re-open a state (the re-open code from Step 4 stays as a safety net).

### The swing graph
- Nodes: non-`I` cells.
- Edge `u -> v`: a legal swing, i.e. exactly the entries of `self.swings[u]` from Step 1
  (same row/column, 1..R tiles, no `I` on the way or at the target, inside the map).
- We need distances **to** D, so we run BFS **from D over reversed edges**.
  The swing relation happens to be symmetric (same tiles, both ends free), but we still build the reverse
  adjacency explicitly from `self.swings`, so correctness does not depend on that argument.

Cost: one BFS over `H*W` cells and about `4R` edges per cell, once. Negligible even on 25x25 maps.

### Why not something simpler
| Heuristic | Problem |
|---|---|
| Manhattan distance / R | Admissible, but weak: one swing changes only one axis, so a diagonal displacement needs >= 2 swings, and walls force detours that Manhattan does not see. |
| `h = 1` (Step 4) | Admissible but gives no direction at all: A* is essentially BFS over the full state space. |
| BFS on the swing graph | Exact for the relaxed problem, sees walls and range, still costs O(1) per node. |

It still ignores fluid. When a plan must wait or detour to a cache, H1 underestimates a lot. That is Step 6.

### `inf` = dead state
If `d(pos)` is undefined (D unreachable from pos), no real plan exists from that state, so `h = inf`.
`astar_search` already handles this: it does not push such a child, and if the root has `h = inf` it returns `None` immediately.

### The `-1` pitfall again (D4)
`h` must check `pos == -1` **before** indexing the table, because `table[-1]` silently returns the value of the last cell.

### What we test
`test_step5` runs **both** heuristics on each problem (fresh problem instances):
- `h = 1` (the Step 4 baseline, passed as a function) and H1 (`p.h`),
- lengths must be **identical** (any difference means H1 is inadmissible or the engine is wrong),
- every plan passes `validate`,
- `h(root) <= optimal length`,
- consistency check on every swing edge: `d(u) <= 1 + d(v)`,
- prints expanded nodes and time for both; H1 should expand fewer (or equal) nodes.

### Results (run 2026-11-28) – GROUND TRUTH for later steps

| problem | optimal length | expanded h=1 | expanded H1 | h1(root) | gap (length - h1(root)) |
|---|---|---|---|---|---|
| 1 | 5 | 16 | 5 | 5 | 0 |
| 2 | None (unsolvable) | 11 | 11 | 5 | – |
| 3 | 5 | 71 | 5 | 5 | 0 |
| 4 | 6 | 74 | 6 | 6 | 0 |
| 5 | 5 | 14 | 5 | 5 | 0 |
| 6 | 3 | 20 | 3 | 3 | 0 |
| 7 | 4 | 14 | 4 | 3 | 1 |
| 8 | 7 | 57 | 26 | 3 | 4 |
| 9 | 5 | 54 | 5 | 5 | 0 |
| 10 | 7 | 20 | 8 | 5 | 2 |
| 11 | 8 | 453 | 40 | 5 | 3 |
| 12 | 13 | 1781 | 297 | 4 | 9 |

All times < 0.01 s. Lengths identical, all plans legal, H1 consistent on every edge.

**Reading the table:**
- Where the gap is 0, H1 is *perfect*: A* expands exactly the nodes on the optimal path (expanded = length).
  These are the problems where fluid is never the bottleneck.
- The gap appears exactly in the problems where the plan must **wait or go to a cache** (7, 8, 10, 11, 12).
  H1 ignores fluid, so it cannot see those extra turns. Problem 12: H1 says 4, the truth is 13.
- That gap is exactly what H2 (Step 6, fluid-aware) targets. On these small maps it does not matter
  (milliseconds), but on the larger competitive maps a gap of 9+ turns can mean millions of expanded states.

### Measurement on `comp_problems` with H1 (2026-11-29, each in its own process, 60 s limit)

| problem | map | P | caches | optimal length | h1(root) | gap | expanded | time |
|---|---|---|---|---|---|---|---|---|
| C1 | 25x25 | 48 | 2 | 16 | 13 | 3 | 891 | 0.02 s |
| C2 | 30x30 | 368 | 2 | 18 | 13 | 5 | 4,914 | 0.05 s |
| C3 | 40x40 | 20 | 3 | 18 | 15 | 3 | 2,326 | 0.04 s |
| C4 | 50x50 | 198 | 4 | 40 | 27 | 13 | 193,485 | 2.06 s |

All four plans are legal (validator). Note the lengths here are H1's, not cross-checked against `h = 1`
(the baseline may be too slow on these maps); H1 is proven admissible, so they are optimal.

**Reading:** the number of expanded nodes grows very fast with the gap (gap 3 -> ~1,000 nodes, gap 13 -> ~190,000).
C4 ("tight web fluid") is exactly the fluid-bound case H1 cannot see. Hidden maps that are larger or tighter could
push this toward the 60 s limit, and the competitive part is ranked on time.

**Decision (user, 2026-11-29):** do Step 6.

---

## Step 6 – Fluid-aware heuristic H2 (with dead-state pruning)

### The idea in one sentence
H1 asks: "how many swings to reach D?"
H2 asks: "how many swings to reach D **with the fluid I have right now**, possibly stopping at caches to refill?"

It is the same principle as H1 (solve a relaxed, easier game exactly), but we drop **fewer** rules,
so the estimate is closer to the truth and A* expands fewer states.

### A small example of what H1 misses
Suppose from cell `p` there are two ways to reach D:

```
route A: 2 swings, but it climbs a tall roof  -> needs 9 fluid
route B: 4 swings, staying on low roofs       -> needs 5 fluid
```

| fluid now | H1 says | the truth (relaxed) | H2 says |
|---|---|---|---|
| 10 | 2 swings | route A: 2 swings | 2 |
| 6 | 2 swings | A is impossible, B: 4 swings | 4 |
| 3 | 2 swings | neither works, must refill at a cache first | swings to a cache + refill + swings from there |
| 3, no reachable cache | 2 swings | **no plan at all** | `inf`, so the state is dropped |

H1 gives the same answer in all four rows. H2 sees the difference.

### Which rules the relaxed game drops
| Rule of the real game | Kept in H2? | Why dropping it is safe (keeps H2 a lower bound) |
|---|---|---|
| Swing geometry (range, walls) | kept | – |
| Swing fluid cost `k + climb` | **kept** | – (this is what is new compared to H1) |
| Villain damage | dropped | It only takes fluid away, so without it the game is easier. |
| `wait` | dropped | It only costs turns. |
| Cache cooldown | dropped | It only forbids refills. |
| Refill amount | relaxed: a refill fills up to `cap` | `cap = max(max_web_fluid, starting_web_fluid)`. The real refill gives `min(max_fluid, f + amount)`, which is never more than `cap`. |

Every dropped rule only makes the real game *harder*, so the relaxed answer is never larger than the real one.
That is exactly **admissibility**, so A* still returns optimal plans.

### Part 1: a table "swings needed for a given fluid" toward one target
Without refills, fluid only goes down, so a route is possible from fluid `f` exactly when its **total** swing
cost is `<= f`. For a target cell `X` (D, or a cache), we want for every cell `p`:

```
F_X[k][p] = the cheapest total swing cost of a route from p to X using at most k swings
T_X(p, f) = the smallest k with F_X[k][p] <= f      (inf if there is none)
```

`T_X(p, f)` is "how many swings I need from `p` to `X` if I have `f` fluid". It is the number H2 uses.

**Storing it compactly.** As `k` grows, `F` can only go down (more swings allowed means more routes to choose from).
It drops only at a few `k`'s, so per cell we store only those **breakpoints**:

```
bp_X[p] = [(k0, F0), (k1, F1), ...]      k increasing, F strictly decreasing
```

In the example above: `bp_D[p] = [(2, 9), (4, 5)]`. Then `T_D(p, f)` is the first `k` in the list whose `F <= f`:
f=10 gives 2, f=6 gives 4, f=3 gives inf.

**Computing it: Bellman-Ford layer by layer** (layer `k` = routes with at most `k` swings):
```
F(X) = 0,  frontier = {X},  k = 0
repeat:
    k += 1
    for each cell q in frontier:
        for each cell p that can swing into q, with cost w:
            candidate for p = w + F(q)              (F(q) as it was after layer k-1)
    keep a candidate only if it is smaller than F(p) so far, and <= cap
    apply the improvements and record (k, new F) as a breakpoint of p
    frontier = the cells that improved in this layer
until the frontier is empty
```
- Only a cell that improved in the previous layer can improve its neighbours, so each layer touches only
  the frontier, not the whole map.
- Values above `cap` are thrown away: Spider-Man never holds more than `cap`, so such a route is useless.
  This keeps the tables small.
- It stops, because the values are non-negative integers that only go down.

We build one such table toward `D` and one toward **each cache**, once, in the constructor.

### Part 2: adding the caches
`G(c)` = at least how many turns are left when Spider-Man stands on cache `c` about to refill
(not counting the final `finish`):

```
G(c) = 1 + min(  T_D(c, cap),                                 # refill, then swing to D
                 min over other caches c':                    # refill, swing to c', continue from there
                     T_c'(c, cap) + G(c')  )
```
The `1` is the refill turn itself. This is a shortest-path problem over the caches only (a handful of nodes).
We solve it by repeating the update until nothing changes.

### Part 3: the heuristic
```
h(pos, f) = 0                                        if finished
h(pos, f) = 1 + min(  T_D(pos, f),                   # go to D without refilling again
                      min over caches c:             # or: first refill at cache c
                          T_c(pos, f) + G(c)  )
```
The leading `1` is the `finish` turn.

### Why it is admissible (never too large)
Take any real plan from `(pos, f)`. Either:
- **it never refills.** Then it reaches D on at most `f` fluid (villains only take more), so it has at least
  `T_D(pos, f)` swings, plus `finish`.
- **its first refill is at some cache `c`.** Then it has at least `T_c(pos, f)` swings before reaching `c`, and at least
  `G(c)` turns from there (the same argument repeated for the next refills).

`h` is the minimum over all these cases, so it is `<=` the length of every real plan.
(Going back to the *same* cache is left out of `G`. In the relaxed game you are already full after
refilling there, so returning never helps.)

### Why it is consistent (A* never has to re-open a state)
Consistent means `h(s) <= 1 + h(s')` on every action `s -> s'`:
- **swing `p -> q` costing `w`:** if `q` needs `k-1` swings, then `p` needs at most `k`. That is exactly the
  Bellman-Ford update.
- **wait:** fluid can only drop, so `h` can only grow.
- **refill at `c`:** before it, `h <= 1 + G(c)` (the "refill here" option, `T_c(c, f) = 0`); after it, `h >= G(c)`.

The test also checks this numerically on every action seen in random walks.

**H2 is never weaker than H1:** any route has at least as many swings as the unweighted BFS distance.

### `inf` = dead state (pruning)
If `h(pos, f) = inf`, no plan exists from this state even in the easier game, so certainly not in the real one.
A* does not push such a state (the Step 4 code already does that).
On an unsolvable problem this can stop the search almost immediately.

### Cost per call: memoization
`h` depends only on `(pos, f)`, not on the villain phase or the cooldowns. So we remember the answer
in a dict keyed by `(pos, f)`. Many states share the same `(pos, f)`, so most calls become one dict lookup.

### What changes in the code
| Where | What |
|---|---|
| `ex1.py`, constructor | build `bp_D`, one `bp_c` per cache, then `G`; an empty memo dict |
| `ex1.py`, new helper | `_T(bp, pos, f)`: walk the breakpoint list |
| `ex1.py`, `h` | H2 with memo (H1's table `self.h1` stays, the tests use it for comparison) |
| `astar_search` | **unchanged** |
| `tests_local.py` | `test_step6`; the measurement script is run again |

### What we deliberately do NOT do (yet)
- Cooldown-aware `G` (e.g. "refilling twice at the same cache takes at least `cooldown + 1` turns").
- Villain-aware bounds.

The plan says: only if a measurement shows a need.

### What we test (`test_step6`)
- `non_comp_problems`: H2 lengths **identical** to the `h = 1` baseline; all plans legal;
  `H2(root) <= optimal`; `H2(root) >= H1(root)`; expanded nodes for H1 and H2 printed side by side.
- Consistency `h(s) <= 1 + h(s')` on every action seen in random walks of the model.
- The `comp_problems` measurement again: the lengths must equal the H1 lengths (16, 18, 18, 40), and expanded nodes
  and time should drop, especially on C4.

### Results (2026-11-30)

**non_comp_problems** (all 7 local tests passed; consistency checked on 67,754 edges):

| problem | optimal | expanded H1 | expanded H2 | H1(root) | H2(root) |
|---|---|---|---|---|---|
| 1 | 5 | 5 | 5 | 5 | 5 |
| 2 | None | 11 | **0** | 5 | **inf** |
| 3 | 5 | 5 | 5 | 5 | 5 |
| 4 | 6 | 6 | 6 | 6 | 6 |
| 5 | 5 | 5 | 5 | 5 | 5 |
| 6 | 3 | 3 | 3 | 3 | 3 |
| 7 | 4 | 4 | 4 | 3 | 4 |
| 8 | 7 | 26 | 7 | 3 | 4 |
| 9 | 5 | 5 | 5 | 5 | 5 |
| 10 | 7 | 8 | 7 | 5 | 7 |
| 11 | 8 | 40 | 10 | 5 | 8 |
| 12 | 13 | 297 | 41 | 4 | 9 |

**comp_problems** (each in its own process, 60 s limit):

| problem | optimal | H1(root) | H2(root) | expanded H1 | expanded H2 | time H1 | time H2 |
|---|---|---|---|---|---|---|---|
| C1 | 16 | 13 | 14 | 891 | 31 | 0.02 s | 0.01 s |
| C2 | 18 | 13 | **18** | 4,914 | 24 | 0.05 s | 0.02 s |
| C3 | 18 | 15 | **18** | 2,326 | 18 | 0.04 s | 0.03 s |
| C4 | 40 | 27 | 30 | 193,485 | 43,169 | 2.06 s | 0.49 s |

Same lengths as before, all plans legal.

**Reading:**
- Problem 2 (unsolvable): H2 proves it at the root (`inf`) and returns `None` without expanding anything.
- C2 and C3: H2 is *exact* at the root, and A* walks straight to the goal (expanded = length).
- C4 is still the hard one: H2 says 30, the truth is 40. The remaining gap of 10 turns comes from what H2 still ignores:
  villain damage, waiting, and **cooldowns** (C4 has "tight web fluid" and 4 caches, so it probably refills
  several times and has to wait for caches). That is where Step 7 (dominance pruning) or a cooldown-aware `G` could help.
