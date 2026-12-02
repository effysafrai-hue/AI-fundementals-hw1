import search
import random
import math
import itertools
import heapq


ids = ["111111111", "111111111"]


class SpiderManProblem(search.Problem):
    """This class implements the Spider-Man web-swinging problem according to the
    problem description file."""

    def __init__(self, initial):
        """`initial` is the input dictionary described in the assignment.
        State = (pos, fluid, phase, cooldowns)  (decisions D1-D4 in CLAUDE.md)."""
        game = initial
        grid = game["map"]
        heights = game["heights"]
        H, W = len(grid), len(grid[0])
        self.H, self.W = H, W

        # ---- map ----
        wall = [[grid[r][c] == 'I' for c in range(W)] for r in range(H)]
        self.goal_cell = None
        for r in range(H):
            for c in range(W):
                if grid[r][c] == 'D':
                    self.goal_cell = r * W + c

        sm = game["spiderman"]
        R = sm["swing_range"]
        self.max_fluid = sm["max_web_fluid"]
        self.villain_damage = sm["villain_damage"]

        # ---- swing list per cell: (dst, base_cost, action) ----
        # base_cost = k + max(0, h_dst - h_src); villain damage is added later.
        self.swings = [[] for _ in range(H * W)]
        for r in range(H):
            for c in range(W):
                if wall[r][c]:
                    continue
                lst = self.swings[r * W + c]
                h_src = heights[r][c]
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    for k in range(1, R + 1):
                        nr, nc = r + dr * k, c + dc * k
                        if not (0 <= nr < H and 0 <= nc < W) or wall[nr][nc]:
                            break  # blocked: no longer swing in this direction either
                        cost = k + max(0, heights[nr][nc] - h_src)
                        lst.append((nr * W + nc, cost, ("swing", (nr, nc))))

        # ---- villains: cycles, P = lcm of periods, sparse dmg[phase] ----
        cycles = []
        for path in game["villains"].values():
            path = [tuple(p) for p in path]
            cyc = path + path[-2:0:-1]          # A B C D -> A B C D C B
            cycles.append([r * W + c for r, c in cyc])
        self.P = 1
        for cyc in cycles:
            self.P = math.lcm(self.P, len(cyc))
        self.dmg = []
        for t in range(self.P):
            d = {}
            for cyc in cycles:
                cell = cyc[t % len(cyc)]
                d[cell] = d.get(cell, 0) + self.villain_damage
            self.dmg.append(d)

        # ---- web caches ----
        self.cache_at = {}
        self.refill_amt = []
        self.cd_len = []
        for i, wc in enumerate(game["web_caches"]):
            r, c = tuple(wc["location"])
            self.cache_at[r * W + c] = i
            self.refill_amt.append(wc["refill_amount"])
            self.cd_len.append(wc["cooldown"])

        # ---- initial state ----
        r0, c0 = tuple(sm["starting_location"])
        start = (r0 * W + c0, sm["starting_web_fluid"], 0,
                 tuple(0 for _ in self.cd_len))

        # ---- heuristic H1: reverse BFS from D over the swing graph ----
        # self.h1[cell] = (min swings from cell to D) + 1 (finish), or inf if unreachable
        rev = [[] for _ in range(H * W)]
        for u in range(H * W):
            for dst, _, _ in self.swings[u]:
                rev[dst].append(u)
        self.h1 = [math.inf] * (H * W)
        if self.goal_cell is not None:
            dist = [-1] * (H * W)
            dist[self.goal_cell] = 0
            frontier = [self.goal_cell]
            while frontier:
                nxt = []
                for v in frontier:
                    for u in rev[v]:
                        if dist[u] < 0:
                            dist[u] = dist[v] + 1
                            nxt.append(u)
                frontier = nxt
            for cell in range(H * W):
                if dist[cell] >= 0:
                    self.h1[cell] = dist[cell] + 1

        # ---- heuristic H2 (Step 6): fluid-aware, see explanation.md ----
        # cap = the most fluid Spider-Man can ever hold
        self.cap = max(self.max_fluid, sm["starting_web_fluid"])
        # min_dmg[q] = damage on q that no timing can avoid (min over all phases)
        self.min_dmg = [0] * (H * W)
        for cyc in cycles:
            for cell in set(cyc):
                if self.min_dmg[cell] == 0:
                    self.min_dmg[cell] = min(d.get(cell, 0) for d in self.dmg)
        # rev_w[q] = [(p, w)]: p can swing into q with fluid cost at least w
        rev_w = [[] for _ in range(H * W)]
        for p in range(H * W):
            for q, cost, _ in self.swings[p]:
                rev_w[q].append((p, cost + self.min_dmg[q]))
        # Part 1: breakpoint tables toward D and toward each cache
        if self.goal_cell is None:
            self.bp_D = [[] for _ in range(H * W)]
        else:
            self.bp_D = self._breakpoints(self.goal_cell, rev_w)
        self.cache_cells = [0] * len(self.cd_len)
        for cell, i in self.cache_at.items():
            self.cache_cells[i] = cell
        self.bp_c = [self._breakpoints(cell, rev_w) for cell in self.cache_cells]
        # Part 2: G[i] = min turns from "on cache i, about to refill" to the end (finish excluded)
        n = len(self.cache_cells)
        G = [1 + self._T(self.bp_D, cell, self.cap) for cell in self.cache_cells]
        changed = True
        while changed:                     # shortest path over the caches, repeat until stable
            changed = False
            for i in range(n):
                for j in range(n):
                    if i != j:
                        cand = 1 + self._T(self.bp_c[j], self.cache_cells[i], self.cap) + G[j]
                        if cand < G[i]:
                            G[i] = cand
                            changed = True
        self.G = G
        self.h_memo = {}                   # (pos, fluid) -> h

        search.Problem.__init__(self, start)

    def _breakpoints(self, target, rev_w):
        """Layered Bellman-Ford toward `target`.
        Returns bp[p] = [(k, F), ...]: with at most k swings, p reaches target with total
        swing cost F (k increasing, F strictly decreasing, F <= cap)."""
        cap = self.cap
        F = [math.inf] * len(rev_w)
        bp = [[] for _ in range(len(rev_w))]
        F[target] = 0
        bp[target].append((0, 0))
        frontier = [target]
        k = 0
        while frontier:
            k += 1
            new = {}
            for q in frontier:
                fq = F[q]                  # value after layer k-1 (F is updated only below)
                for p, w in rev_w[q]:
                    v = w + fq
                    if v <= cap and v < F[p] and v < new.get(p, math.inf):
                        new[p] = v
            for p, v in new.items():
                F[p] = v
                bp[p].append((k, v))
            frontier = list(new)
        return bp

    @staticmethod
    def _T(bp, cell, f):
        """Fewest swings from cell to the table's target with fluid f (inf if impossible)."""
        for k, need in bp[cell]:
            if need <= f:
                return k
        return math.inf

    FINISHED = (-1, 0, 0, ())

    def _successors(self, state):
        """The ONLY place where the game rules live.
        Returns a list of (action, next_state) for all legal actions."""
        pos, fluid, phase, cds = state
        if pos == -1:                      # finished: check BEFORE any table lookup
            return []
        if pos == self.goal_cell:          # on D the only useful action is finish
            return [(("finish",), self.FINISHED)]

        nphase = (phase + 1) % self.P      # villains move -> positions at time t+1
        d = self.dmg[nphase]
        ncds = tuple(x - 1 if x > 0 else 0 for x in cds)
        out = []

        for dst, cost, action in self.swings[pos]:
            nf = fluid - cost - d.get(dst, 0)
            if nf >= 0:
                out.append((action, (dst, nf, nphase, ncds)))

        nf = fluid - d.get(pos, 0)
        if nf >= 0:
            out.append((("wait",), (pos, nf, nphase, ncds)))

        i = self.cache_at.get(pos)
        if i is not None and cds[i] == 0:
            nf = min(self.max_fluid, fluid + self.refill_amt[i]) - d.get(pos, 0)
            if nf >= 0:
                rcds = ncds[:i] + (self.cd_len[i],) + ncds[i + 1:]
                out.append((("refill",), (pos, nf, nphase, rcds)))
        return out

    def actions(self, state):
        """Return the valid actions that can be executed in the given state."""
        return [a for a, _ in self._successors(state)]

    def result(self, state, action):
        """Return the state that results from executing the given action in the given state."""
        for a, s in self._successors(state):
            if a == action:
                return s
        raise ValueError("illegal action %r in state %r" % (action, state))

    def goal_test(self, state):
        """Return True if the state is a goal state."""
        return state[0] == -1

    def h(self, node):
        """
        Heuristic function for A* search.
        Estimates the minimum number of turns needed to reach the goal.
        H2 (Step 6): fluid-aware relaxation (no villains, no waits, no cooldowns,
        refill fills to cap). inf = dead state. Memoized on (pos, fluid).
        """
        pos, f = node.state[0], node.state[1]
        if pos == -1:                      # finished: check BEFORE indexing (tables[-1] = last cell!)
            return 0
        key = (pos, f)
        v = self.h_memo.get(key)
        if v is None:
            best = self._T(self.bp_D, pos, f)              # no more refills
            for i, bpc in enumerate(self.bp_c):            # first refill at cache i
                t = self._T(bpc, pos, f) + self.G[i]
                if t < best:
                    best = t
            v = 1 + best                                   # + finish
            self.h_memo[key] = v
        return v


def create_spiderman_problem(game):
    return SpiderManProblem(game)


def astar_search(problem, heuristic):
    """Return the goal node if found, None otherwise.
    Graph-search A*: goal test on pop, dominance pruning (Step 7).
    Heap entry: (f, -g, counter, label, node) -> ties on f go to the larger g (D6).

    Dominance: for key = (pos, phase, cooldowns), label A = [g, fluid, alive]
    dominates B if g_A <= g_B and fluid_A >= fluid_B. fronts[key] holds the
    labels not dominated by each other; a dominated label is marked dead and
    skipped when popped."""
    root = search.Node(problem.initial)
    h0 = heuristic(root)
    if h0 == math.inf:
        return None
    pos, fluid, phase, cds = problem.initial
    root_label = [0, fluid, True]
    fronts = {(pos, phase, cds): [root_label]}
    counter = itertools.count()
    heap = [(h0, 0, next(counter), root_label, root)]
    while heap:
        _, neg_g, _, label, node = heapq.heappop(heap)
        if not label[2]:
            continue                      # dominated after it was pushed
        state = node.state
        if problem.goal_test(state):
            return node                   # goal test on POP -> optimal
        g2 = 1 - neg_g                    # = g + 1
        for action, s2 in problem._successors(state):
            p2, f2, ph2, cd2 = s2
            key = (p2, ph2, cd2)
            front = fronts.get(key)
            if front is not None:
                dominated = False
                for lab in front:
                    if lab[0] <= g2 and lab[1] >= f2:
                        dominated = True
                        break
                if dominated:
                    continue              # an existing label is at least as good
            child = search.Node(s2, node, action, g2)
            h2 = heuristic(child)
            if h2 == math.inf:
                continue                  # provably no plan from s2
            new_label = [g2, f2, True]
            if front is None:
                fronts[key] = [new_label]
            else:
                keep = [new_label]
                for lab in front:
                    if g2 <= lab[0] and f2 >= lab[1]:
                        lab[2] = False    # the new label dominates it
                    else:
                        keep.append(lab)
                fronts[key] = keep
            heapq.heappush(heap, (g2 + h2, -g2, next(counter), new_label, child))
    return None
