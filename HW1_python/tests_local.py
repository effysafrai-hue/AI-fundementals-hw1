"""Local tests only. NOT submitted, never imported by ex1.py."""
import random
import ex1
from problems import non_comp_problems


# =============================================================================
# Step 3: independent validator.
# Written from the PDF wording, on the RAW input dict. It must NOT use any
# table or helper from ex1 (absolute turn numbers, (r, c) tuples, no phases,
# no cooldown counters), so that a modeling bug in ex1 shows up as a mismatch.
# =============================================================================

class _Static:
    """The raw game, unpacked once (shared by all copies of a Sim)."""

    def __init__(self, game):
        self.grid = game["map"]
        self.heights = game["heights"]
        self.H, self.W = len(self.grid), len(self.grid[0])
        sm = game["spiderman"]
        self.start = tuple(sm["starting_location"])
        self.start_fluid = sm["starting_web_fluid"]
        self.max_fluid = sm["max_web_fluid"]
        self.R = sm["swing_range"]
        self.vdmg = sm["villain_damage"]
        self.villains = [[tuple(p) for p in path] for path in game["villains"].values()]
        self.caches = [(tuple(c["location"]), c["refill_amount"], c["cooldown"])
                       for c in game["web_caches"]]


def villain_at(path, t):
    """Where a villain stands after turn t (t = 0 is the start).
    Back and forth by bouncing an index -- deliberately NOT the cycle list of ex1."""
    L = len(path)
    if L == 1:
        return path[0]
    m = t % (2 * (L - 1))
    return path[m] if m < L else path[2 * (L - 1) - m]


class Sim:
    """Plays the game turn by turn, exactly as the PDF describes it."""

    def __init__(self, game=None, _static=None):
        self.s = _static or _Static(game)
        self.t = 0                       # number of turns played so far
        self.pos = self.s.start          # (r, c)
        self.fluid = self.s.start_fluid
        self.finished = False
        self.last_refill = {}            # cache index -> turn number of its last refill

    def clone(self):
        c = Sim(_static=self.s)
        c.t, c.pos, c.fluid, c.finished = self.t, self.pos, self.fluid, self.finished
        c.last_refill = dict(self.last_refill)
        return c

    def step(self, action):
        """Play one turn. Returns None if legal, else a string saying why not.
        After an illegal step the Sim is in an undefined state (use a clone)."""
        s = self.s
        if self.finished:
            return "action after finish"
        if not isinstance(action, tuple) or len(action) == 0:
            return "action %r is not a non-empty tuple" % (action,)
        turn = self.t + 1
        r, c = self.pos
        kind = action[0]

        # 1-2. the action takes effect
        if kind == "swing":
            if len(action) != 2 or not isinstance(action[1], tuple) or len(action[1]) != 2:
                return "bad swing format %r" % (action,)
            tr, tc = action[1]
            if tr != r and tc != c:
                return "swing is not along a row or a column"
            k = abs(tr - r) + abs(tc - c)
            if not 1 <= k <= s.R:
                return "swing distance %d not in 1..%d" % (k, s.R)
            dr = (tr > r) - (tr < r)
            dc = (tc > c) - (tc < c)
            for i in range(1, k + 1):        # every tile on the way AND the target
                rr, cc = r + dr * i, c + dc * i
                if not (0 <= rr < s.H and 0 <= cc < s.W):
                    return "swing leaves the map"
                if s.grid[rr][cc] == 'I':
                    return "swing crosses or lands on I at %r" % ((rr, cc),)
            self.fluid -= k + max(0, s.heights[tr][tc] - s.heights[r][c])
            self.pos = (tr, tc)
        elif kind == "wait":
            if len(action) != 1:
                return "bad wait format"
        elif kind == "refill":
            if len(action) != 1:
                return "bad refill format"
            idx = [i for i, (loc, _, _) in enumerate(s.caches) if loc == self.pos]
            if not idx:
                return "refill not on a cache"
            i = idx[0]
            _, amount, cooldown = s.caches[i]
            # refill at turn t -> usable again at turn t + cooldown + 1
            if i in self.last_refill and turn < self.last_refill[i] + cooldown + 1:
                return "cache still cooling down (turn %d)" % turn
            self.fluid = min(s.max_fluid, self.fluid + amount)   # refill BEFORE damage
            self.last_refill[i] = turn
        elif kind == "finish":
            if len(action) != 1:
                return "bad finish format"
            if s.grid[r][c] != 'D':
                return "finish not on D"
            self.finished = True             # the game ends here: no villain move, no damage
            self.t = turn
            return None
        else:
            return "unknown action %r" % (action,)

        # 3-4. villains move, damage from end-of-turn positions
        self.t = turn
        hits = sum(1 for path in s.villains if villain_at(path, turn) == self.pos)
        self.fluid -= hits * s.vdmg
        if self.fluid < 0:
            return "fluid %d < 0 at turn %d" % (self.fluid, turn)
        return None


def validate(game, plan):
    """Replay a full plan. Returns (ok, message)."""
    sim = Sim(game)
    for n, a in enumerate(plan, 1):
        err = sim.step(a)
        if err:
            return False, "turn %d: %s" % (n, err)
    if not sim.finished:
        return False, "plan does not end with ('finish',)"
    return True, "ok, %d turns, final fluid %d" % (len(plan), sim.fluid)


def test_step1():
    # Swing cost: 3 tiles, height 1 -> 4, expect 3 + 3 = 6.
    g = {
        "map": [['P', 'P', 'P', 'P', 'D']],
        "heights": [[1, 0, 0, 4, 0]],
        "spiderman": {"starting_location": (0, 0), "starting_web_fluid": 9, "max_web_fluid": 9,
                      "swing_range": 3, "villain_damage": 5},
        "villains": {"V": [(0, 1), (0, 2), (0, 3)]},     # path A,B,C
        "web_caches": [{"location": [0, 2], "refill_amount": 4, "cooldown": 2}],
    }
    p = ex1.SpiderManProblem(g)
    print("initial:", p.initial)
    print("swings from (0,0):", p.swings[0])
    cost_to_3 = [cost for dst, cost, a in p.swings[0] if dst == 3]
    assert cost_to_3 == [6], cost_to_3

    # Villain A,B,C -> A B C B A B over t = 0..5  (cells 1,2,3,2,1,2)
    print("P =", p.P, " dmg per phase:", p.dmg)
    seq = [list(p.dmg[t % p.P].keys())[0] for t in range(6)]
    assert seq == [1, 2, 3, 2, 1, 2], seq
    assert p.P == 4

    # Walls stop the scan; LCM of periods 4 and 6 is 12.
    g2 = {
        "map": [['P', 'I', 'P'], ['P', 'P', 'P'], ['P', 'P', 'D']],
        "heights": [[0] * 3] * 3,
        "spiderman": {"starting_location": (0, 0), "starting_web_fluid": 9, "max_web_fluid": 9,
                      "swing_range": 2, "villain_damage": 1},
        "villains": {"a": [(1, 0), (1, 1), (1, 2)],          # period 4
                     "b": [(2, 0), (2, 1), (2, 2), (1, 2)]},  # period 6
        "web_caches": [],
    }
    p2 = ex1.SpiderManProblem(g2)
    dsts = sorted(d for d, _, _ in p2.swings[0])
    assert dsts == [3, 6], dsts          # right is blocked by I at (0,1)
    assert p2.P == 12, p2.P
    assert p2.cache_at == {} and p2.initial[3] == ()
    print("step 1: all checks passed")


def _game(row, start, fluid, max_fluid, dmg, villains=None, caches=None, heights=None):
    """Helper: a one-row map."""
    return {
        "map": [list(row)],
        "heights": [heights or [0] * len(row)],
        "spiderman": {"starting_location": start, "starting_web_fluid": fluid,
                      "max_web_fluid": max_fluid, "swing_range": 2, "villain_damage": dmg},
        "villains": villains or {},
        "web_caches": caches or [],
    }


def test_step2():
    # (a) PDF: swing 1 tile onto a villain's end tile: 9 - 1 - 5 = 3
    p = ex1.SpiderManProblem(_game("PPPD", (0, 0), 9, 9, 5, villains={"V": [(0, 1)]}))
    s = p.result(p.initial, ("swing", (0, 1)))
    print("(a)", s)
    assert s[1] == 3, s
    # swing of 2 tiles to (0,2) has no villain: 9 - 2 = 7
    assert p.result(p.initial, ("swing", (0, 2)))[1] == 7

    # (b) PDF: refill before damage: 2 + 4 - 3 = 3 (villain stays on the start tile;
    #     no damage at time 0, but damage after the turn)
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 2, 10, 3, villains={"V": [(0, 0)]},
                                   caches=[{"location": (0, 0), "refill_amount": 4, "cooldown": 2}]))
    s = p.result(p.initial, ("refill",))
    print("(b)", s)
    assert s[1] == 3, s
    # waiting instead would give 2 - 3 < 0 -> illegal
    assert ("wait",) not in p.actions(p.initial)

    # (c) PDF: cooldown 2, refill at turn 1 -> blocked at turns 2, 3; usable at turn 4
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 5, 10, 3,
                                   caches=[{"location": (0, 0), "refill_amount": 4, "cooldown": 2}]))
    s = p.initial
    assert ("refill",) in p.actions(s)          # turn 1
    s = p.result(s, ("refill",))
    assert ("refill",) not in p.actions(s)      # turn 2
    s = p.result(s, ("wait",))
    assert ("refill",) not in p.actions(s)      # turn 3
    s = p.result(s, ("wait",))
    assert ("refill",) in p.actions(s)          # turn 4
    print("(c) cooldown ok, state before turn 4:", s)
    # refill when full is legal and caps at max
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 10, 10, 3,
                                   caches=[{"location": (0, 0), "refill_amount": 4, "cooldown": 2}]))
    assert p.result(p.initial, ("refill",))[1] == 10

    # (d) fluid exactly 0 is legal; -1 is not
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 2, 10, 3))
    assert ("swing", (0, 2)) in p.actions(p.initial)      # 2 - 2 = 0
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 1, 10, 3))
    assert ("swing", (0, 2)) not in p.actions(p.initial)  # 1 - 2 < 0

    # (e) on D: only finish; after finish: goal, no actions
    p = ex1.SpiderManProblem(_game("PPD", (0, 2), 5, 10, 3))
    assert p.actions(p.initial) == [("finish",)]
    s = p.result(p.initial, ("finish",))
    assert p.goal_test(s) and not p.goal_test(p.initial)
    assert p.actions(s) == []

    # (f) height: climbing costs, dropping is free
    p = ex1.SpiderManProblem(_game("PPD", (0, 0), 10, 10, 3, heights=[0, 3, 0]))
    assert p.result(p.initial, ("swing", (0, 1)))[1] == 10 - 1 - 3
    s = p.result(p.initial, ("swing", (0, 1)))
    assert p.result(s, ("swing", (0, 2)))[1] == 6 - 1
    print("step 2: all checks passed")


def _prefix_error(game, plan):
    """Error of the first illegal action in a (possibly unfinished) plan, or None."""
    sim = Sim(game)
    for a in plan:
        err = sim.step(a)
        if err:
            return err
    return None


def test_step3_validator():
    """Part A: the validator itself must accept legal plans and reject illegal ones."""
    g1 = non_comp_problems[0]        # 3x3, range 1, fluid 10, no villains
    ok, msg = validate(g1, [("swing", (0, 1)), ("swing", (0, 2)), ("swing", (1, 2)),
                            ("swing", (2, 2)), ("finish",)])
    assert ok and "final fluid 6" in msg, msg
    bad_plans = [
        [("swing", (1, 1))],                          # diagonal
        [("swing", (0, 2))],                          # out of range (R = 1)
        [("swing", (0, 1))],                          # no finish at the end
        [("finish",)],                                # finish not on D
        [("swing", [0, 1]), ("finish",)],             # target is a list, not a tuple
        ["wait"],                                     # action is not a tuple
        [("swing", (0, -1))],                         # leaves the map
    ]
    for plan in bad_plans:
        ok, msg = validate(g1, plan)
        assert not ok, plan
    # action after finish
    p_on_d = _game("PPD", (0, 2), 5, 10, 3)
    assert not validate(p_on_d, [("finish",), ("wait",)])[0]
    assert validate(p_on_d, [("finish",)])[0]

    # swing over a wall: problem 4, (1,0) is I
    assert _prefix_error(non_comp_problems[3], [("swing", (2, 0))]) is not None

    # PDF numbers
    g = _game("PPPD", (0, 0), 9, 9, 5, villains={"V": [(0, 1)]})
    sim = Sim(g)
    assert sim.step(("swing", (0, 1))) is None and sim.fluid == 3            # 9 - 1 - 5
    g = _game("PPD", (0, 0), 2, 10, 3, villains={"V": [(0, 0)]},
              caches=[{"location": (0, 0), "refill_amount": 4, "cooldown": 2}])
    sim = Sim(g)
    assert sim.step(("refill",)) is None and sim.fluid == 3                  # 2 + 4 - 3
    g = _game("PPD", (0, 0), 5, 10, 3,
              caches=[{"location": (0, 0), "refill_amount": 4, "cooldown": 2}])
    assert _prefix_error(g, [("refill",), ("refill",)]) is not None          # turn 2 blocked
    assert _prefix_error(g, [("refill",), ("wait",), ("refill",)]) is not None  # turn 3 blocked
    assert _prefix_error(g, [("refill",), ("wait",), ("wait",), ("refill",)]) is None  # turn 4
    # exactly 0 is legal, below 0 is not
    assert _prefix_error(_game("PPD", (0, 0), 2, 10, 3), [("swing", (0, 2))]) is None
    assert _prefix_error(_game("PPD", (0, 0), 1, 10, 3), [("swing", (0, 2))]) is not None
    # villain walk A,B,C -> A B C B A B
    assert [villain_at(["A", "B", "C"], t) for t in range(6)] == list("ABCBAB")
    print("step 3 (validator self-test): all checks passed")


def _candidates(sim):
    """Every action worth trying from here, legal or not (including too-long swings)."""
    r, c = sim.pos
    out = [("wait",), ("refill",), ("finish",)]
    for k in range(1, sim.s.R + 2):
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            out.append(("swing", (r + dr * k, c + dc * k)))
    return out


def crosscheck(game, walks, length, rng):
    """Part B: random walks through the ex1 model. At every visited state, every
    candidate action must be legal in ex1  <=>  legal in the validator, and the
    resulting position and fluid must agree. Returns the number of comparisons."""
    p = ex1.SpiderManProblem(game)
    W = p.W
    checked = 0
    for _ in range(walks):
        state, sim = p.initial, Sim(game)
        for _ in range(length):
            model = dict(p._successors(state))
            on_d = sim.s.grid[sim.pos[0]][sim.pos[1]] == 'D'
            for a in _candidates(sim):
                trial = sim.clone()
                legal_v = trial.step(a) is None
                legal_m = a in model
                if on_d and a != ("finish",):
                    # on D the model generates only finish (on purpose, see explanation.md)
                    assert not legal_m, (a, state)
                    continue
                assert legal_v == legal_m, ("MISMATCH", a, "model:", legal_m,
                                            "validator:", legal_v, "state:", state, "turn:", sim.t)
                if legal_m and not trial.finished:
                    ns = model[a]
                    assert ns[0] == trial.pos[0] * W + trial.pos[1], ("pos", a, ns, trial.pos)
                    assert ns[1] == trial.fluid, ("fluid", a, ns, trial.fluid)
                checked += 1
            if not model:
                break
            items = list(model.items())
            refills = [it for it in items if it[0] == ("refill",)]
            # bias toward refills so that cooldowns get exercised
            a, state = refills[0] if refills and rng.random() < 0.3 else rng.choice(items)
            assert sim.step(a) is None
            if sim.finished:
                assert p.goal_test(state)
                break
    return checked


def test_step3_crosscheck():
    rng = random.Random(12345)
    total = 0
    for n, game in enumerate(non_comp_problems, 1):
        k = crosscheck(game, walks=100, length=30, rng=rng)
        print("  problem %2d: %6d comparisons, no mismatch" % (n, k))
        total += k
    print("step 3 (cross-check model vs validator): %d comparisons, all agree" % total)


def h_trivial(node):
    """The Step 4 baseline heuristic, kept here for comparisons."""
    return 0 if node.state[0] == -1 else 1


def astar_reference(problem, heuristic):
    """Frozen copy of the Step 6 A* (best_g per exact state, no dominance). For comparisons only."""
    import heapq
    import itertools
    import math
    import search
    root = search.Node(problem.initial)
    h0 = heuristic(root)
    if h0 == math.inf:
        return None
    counter = itertools.count()
    heap = [(h0, 0, next(counter), root)]
    best_g = {root.state: 0}
    while heap:
        _, neg_g, _, node = heapq.heappop(heap)
        g = -neg_g
        state = node.state
        if g > best_g[state]:
            continue
        if problem.goal_test(state):
            return node
        g2 = g + 1
        for action, s2 in problem._successors(state):
            if g2 < best_g.get(s2, math.inf):
                best_g[s2] = g2
                child = search.Node(s2, node, action, g2)
                h2 = heuristic(child)
                if h2 == math.inf:
                    continue
                heapq.heappush(heap, (g2 + h2, -g2, next(counter), child))
    return None


def h1_of(p):
    """The Step 5 heuristic H1 of problem p, as a function (p.h is now H2)."""
    return lambda node: 0 if node.state[0] == -1 else p.h1[node.state[0]]


def solve_counted(game, heuristic=None, hmaker=None, search_fn=None):
    """Build + solve one problem; also count expanded nodes (calls to _successors).
    heuristic: a fixed function; hmaker: p -> heuristic (for H1);
    neither: the problem's own p.h.  search_fn: default ex1.astar_search."""
    import time
    t0 = time.time()
    p = ex1.create_spiderman_problem(game)
    calls = [0]
    real = p._successors

    def counted(state):
        calls[0] += 1
        return real(state)
    p._successors = counted               # instance attribute shadows the method
    if heuristic is None:
        heuristic = hmaker(p) if hmaker else p.h
    node = (search_fn or ex1.astar_search)(p, heuristic)
    plan = None if node is None else [n.action for n in node.path()[1:]]
    return p, node, plan, time.time() - t0, calls[0]


def test_step4():
    known = {1: 5, 2: None, 3: 5}
    print("problem | length | expanded |   time      (h = 1 baseline)")
    for n, game in enumerate(non_comp_problems, 1):
        p, node, plan, dt, expanded = solve_counted(game, h_trivial)
        length = None if plan is None else len(plan)
        print("  %5d | %6s | %8d | %5.2fs" % (n, length, expanded, dt))
        if n in known:
            assert length == known[n], (n, length, known[n])
        if plan is not None:
            ok, msg = validate(game, plan)
            assert ok, (n, msg, plan)
            assert p.h(search_node_root(p)) <= length
    print("step 4: all plans legal, known lengths match")


def search_node_root(p):
    import search
    return search.Node(p.initial)


def test_step5():
    print("problem | len h=1 | len H1 | expanded h=1 | expanded H1 | time h=1 | time H1 | h1(root)")
    for n, game in enumerate(non_comp_problems, 1):
        _, _, plan0, dt0, ex0 = solve_counted(game, h_trivial)
        p, _, plan1, dt1, ex1_ = solve_counted(game, hmaker=h1_of)
        len0 = None if plan0 is None else len(plan0)
        len1 = None if plan1 is None else len(plan1)
        hroot = h1_of(p)(search_node_root(p))
        print("  %5d | %7s | %6s | %12d | %11d | %7.2fs | %6.2fs | %s"
              % (n, len0, len1, ex0, ex1_, dt0, dt1, hroot))
        assert len0 == len1, ("LENGTH DIFFERS", n, len0, len1)
        if plan1 is not None:
            ok, msg = validate(game, plan1)
            assert ok, (n, msg, plan1)
            assert hroot <= len1, (n, hroot, len1)
        # consistency on every swing edge: h1(u) <= 1 + h1(v)
        for u in range(p.H * p.W):
            for v, _, _ in p.swings[u]:
                assert p.h1[u] <= 1 + p.h1[v], (n, u, v, p.h1[u], p.h1[v])
    print("step 5: H1 lengths identical to baseline, all plans legal, H1 consistent")


def test_step6():
    import search
    print("problem | len h=1 | len H2 | expanded H1 | expanded H2 | time H1 | time H2 | H1(root) | H2(root)")
    for n, game in enumerate(non_comp_problems, 1):
        _, _, plan0, _, _ = solve_counted(game, h_trivial)
        _, _, _, dt1, exp1 = solve_counted(game, hmaker=h1_of)
        p, _, plan2, dt2, exp2 = solve_counted(game)             # p.h = H2
        len0 = None if plan0 is None else len(plan0)
        len2 = None if plan2 is None else len(plan2)
        root = search_node_root(p)
        h1r, h2r = h1_of(p)(root), p.h(root)
        print("  %5d | %7s | %6s | %11d | %11d | %6.2fs | %6.2fs | %8s | %8s"
              % (n, len0, len2, exp1, exp2, dt1, dt2, h1r, h2r))
        assert len0 == len2, ("LENGTH DIFFERS", n, len0, len2)
        assert h2r >= h1r, ("H2 weaker than H1", n, h1r, h2r)
        if plan2 is not None:
            ok, msg = validate(game, plan2)
            assert ok, (n, msg, plan2)
            assert h2r <= len2, ("H2 overestimates at root", n, h2r, len2)

    # consistency h(s) <= 1 + h(s') on every action seen in random walks
    rng = random.Random(777)
    edges = 0
    for n, game in enumerate(non_comp_problems, 1):
        p = ex1.SpiderManProblem(game)
        for _ in range(100):
            s = p.initial
            for _ in range(30):
                succ = p._successors(s)
                hs = p.h(search.Node(s))
                for a, s2 in succ:
                    hs2 = p.h(search.Node(s2))
                    assert hs <= 1 + hs2, ("NOT CONSISTENT", n, s, a, s2, hs, hs2)
                    edges += 1
                if not succ:
                    break
                s = rng.choice(succ)[1]
    print("step 6: H2 lengths identical to baseline, all plans legal, "
          "H1 <= H2 <= optimal at root, consistent on %d edges" % edges)


def test_step7():
    from problems import comp_problems
    # (a) small problems: new A* + H2 vs the independent baseline (reference A* + h = 1)
    for n, game in enumerate(non_comp_problems, 1):
        _, _, plan0, _, _ = solve_counted(game, h_trivial, search_fn=astar_reference)
        _, _, plan7, _, _ = solve_counted(game)
        len0 = None if plan0 is None else len(plan0)
        len7 = None if plan7 is None else len(plan7)
        assert len0 == len7, ("LENGTH DIFFERS", n, len0, len7)
        if plan7 is not None:
            ok, msg = validate(game, plan7)
            assert ok, (n, msg, plan7)
    print("step 7 (a): non_comp lengths identical to the h = 1 baseline, all plans legal")

    # (b) competitive maps: Step 6 A* vs Step 7 A*, both with H2
    print("problem | len step6 | len step7 | expanded step6 | expanded step7 | time step6 | time step7")
    for n, game in enumerate(comp_problems, 1):
        _, _, plan6, dt6, ex6 = solve_counted(game, search_fn=astar_reference)
        _, _, plan7, dt7, ex7 = solve_counted(game)
        len6 = None if plan6 is None else len(plan6)
        len7 = None if plan7 is None else len(plan7)
        print("     C%d | %9s | %9s | %14d | %14d | %9.2fs | %9.2fs"
              % (n, len6, len7, ex6, ex7, dt6, dt7))
        assert len6 == len7, ("LENGTH DIFFERS", n, len6, len7)
        if plan7 is not None:
            ok, msg = validate(game, plan7)
            assert ok, (n, msg, plan7)
    print("step 7 (b): comp lengths identical to Step 6, all plans legal")


def random_game(rng):
    """A random small map using every feature of the game, with tight fluid."""
    H, W = rng.randint(2, 5), rng.randint(2, 5)
    grid = [['I' if rng.random() < 0.2 else 'P' for _ in range(W)] for _ in range(H)]
    free = [(r, c) for r in range(H) for c in range(W) if grid[r][c] == 'P']
    if not free:
        grid[0][0] = 'P'
        free = [(0, 0)]
    D = rng.choice(free)
    grid[D[0]][D[1]] = 'D'
    start = rng.choice(free)                       # may be D itself
    heights = [[rng.randint(0, 3) for _ in range(W)] for _ in range(H)]
    others = [x for x in free if x != D]           # villains and caches never on D
    others_set = set(others)

    villains = {}
    for v in range(rng.randint(0, 3)):
        if not others:
            break
        path = [rng.choice(others)]
        for _ in range(rng.randint(0, 3)):         # 1..4 cells, adjacent steps
            r, c = path[-1]
            nbrs = [(r + dr, c + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if (r + dr, c + dc) in others_set]
            if not nbrs:
                break
            path.append(rng.choice(nbrs))
        villains["V%d" % v] = path

    caches = []
    for loc in rng.sample(others, min(rng.randint(0, 2), len(others))):
        caches.append({"location": loc, "refill_amount": rng.randint(1, 6),
                       "cooldown": rng.randint(0, 3)})

    max_fluid = rng.randint(3, 12)
    fluid = rng.randint(0, max_fluid)
    if rng.random() < 0.1:
        fluid = max_fluid + rng.randint(1, 5)      # edge case: start above max
    return {
        "map": grid,
        "heights": heights,
        "spiderman": {"starting_location": start, "starting_web_fluid": fluid,
                      "max_web_fluid": max_fluid, "swing_range": rng.randint(1, 3),
                      "villain_damage": rng.randint(1, 4)},
        "villains": villains,
        "web_caches": caches,
    }


def test_step8(n_maps=300, seed=2026):
    import search
    import time
    t0 = time.time()
    solvable = unsolvable = 0
    for i in range(n_maps):
        # one independent rng per map, so map #i can be rebuilt alone: random_game(random.Random(seed * 1000003 + i))
        game = random_game(random.Random(seed * 1000003 + i))
        try:
            _, _, plan_ref, _, _ = solve_counted(game, h_trivial, search_fn=astar_reference)
            _, _, plan, _, _ = solve_counted(game)
            len_ref = None if plan_ref is None else len(plan_ref)
            length = None if plan is None else len(plan)
            # 1. same length as the reference
            assert len_ref == length, ("LENGTH DIFFERS", "reference:", len_ref, "ours:", length)
            if plan is not None:
                # 2. our plan is legal
                ok, msg = validate(game, plan)
                assert ok, ("ILLEGAL PLAN", msg, plan)
                # 3. H2 admissible at every state on the reference's optimal path
                q = ex1.SpiderManProblem(game)
                s = q.initial
                for j, a in enumerate(plan_ref):
                    hv = q.h(search.Node(s))
                    remaining = len(plan_ref) - j
                    assert hv <= remaining, ("H2 OVERESTIMATES", "state:", s, "h:", hv,
                                             "remaining:", remaining)
                    s = q.result(s, a)
                solvable += 1
            else:
                unsolvable += 1
            # 4. model vs validator on this map
            crosscheck(game, walks=10, length=20, rng=random.Random(i))
        except AssertionError:
            print("\nFAILED on map #%d (seed %d). Input:" % (i, seed))
            print(game)
            raise
    print("step 8: %d random maps (%d solvable, %d unsolvable), all agree with the reference, "
          "all plans legal, H2 admissible on the optimal paths  [%.1fs]"
          % (n_maps, solvable, unsolvable, time.time() - t0))


def test_step9_villain_aware():
    """The three examples of explanation.md, Step 9, fix 1: map S . G D, range 1, damage 100, cap 20."""
    import search

    def game(villains):
        return {"map": [['P', 'P', 'P', 'D']], "heights": [[0, 0, 0, 0]],
                "spiderman": {"starting_location": (0, 0), "starting_web_fluid": 20,
                              "max_web_fluid": 20, "swing_range": 1, "villain_damage": 100},
                "villains": villains, "web_caches": []}

    G, X = (0, 2), (0, 1)
    cases = [
        ("stationary on G", {"v": [G]}, math_inf(), None),
        ("walking G, X", {"v": [G, X]}, 4, 5),
        ("A: G,X  B: X,G (always covered)", {"a": [G, X], "b": [X, G]}, math_inf(), None),
    ]
    for name, villains, h_expected, len_expected in cases:
        g = game(villains)
        p = ex1.SpiderManProblem(g)
        h_root = p.h(search.Node(p.initial))
        _, _, plan, _, _ = solve_counted(g)
        _, _, plan_ref, _, _ = solve_counted(g, h_trivial, search_fn=astar_reference)
        length = None if plan is None else len(plan)
        length_ref = None if plan_ref is None else len(plan_ref)
        print("  %-34s h(root)=%-4s length=%s (reference %s)" % (name, h_root, length, length_ref))
        assert h_root == h_expected, (name, h_root, h_expected)
        assert length == len_expected == length_ref, (name, length, len_expected, length_ref)
        if plan is not None:
            assert validate(g, plan)[0], (name, plan)
    print("step 9 (villain-aware H2): all three examples as expected")


def math_inf():
    import math
    return math.inf


if __name__ == "__main__":
    test_step1()
    test_step2()
    test_step3_validator()
    test_step3_crosscheck()
    test_step4()
    test_step5()
    test_step6()
    test_step7()
    test_step8()
    test_step9_villain_aware()
