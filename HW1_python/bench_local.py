"""Step 9 benchmarks. Local only, NOT submitted, never imported by ex1.py.

    py bench_local.py          Part A (official runner on comp_problems) + Part B (hard maps)
    py bench_local.py <name>   run one Part B map in this process (used internally, or for profiling)
"""
import random
import subprocess
import sys
import time


def _row(r, c0, c1):
    return [(r, c) for c in range(c0, c1 + 1)]


def _col(c, r0, r1):
    return [(r, c) for r in range(r0, r1 + 1)]


# ----------------------------------------------------------------------------
# Part B maps
# ----------------------------------------------------------------------------
def _c4_grid():
    return [["D" if (i, j) == (49, 49) else
             "I" if ((10 <= i <= 12 and 10 <= j <= 40) or (30 <= i <= 35 and 8 <= j <= 30)
                     or (20 <= i <= 25 and 35 <= j <= 49)
                     or (j == 25 and (13 <= i <= 29 or i >= 36) and i != 45)) else "P"
             for j in range(50)] for i in range(50)]


def _c4_heights():
    return [[(i // 25) * 2 + (j // 25) for j in range(50)] for i in range(50)]


def c4_big_P():
    """C4, but 5 villains with periods 14, 16, 18, 20, 10 -> P = lcm = 5040."""
    return {
        "map": _c4_grid(), "heights": _c4_heights(),
        "spiderman": {"starting_location": (0, 0), "starting_web_fluid": 30, "max_web_fluid": 60,
                      "swing_range": 4, "villain_damage": 8},
        "villains": {"a": _col(5, 0, 7), "b": _row(45, 20, 28), "c": _col(44, 0, 9),
                     "d": _row(15, 0, 10), "e": _row(2, 30, 35)},
        "web_caches": [{"location": (5, 6), "refill_amount": 30, "cooldown": 5},
                       {"location": (16, 30), "refill_amount": 30, "cooldown": 5},
                       {"location": (40, 40), "refill_amount": 30, "cooldown": 5},
                       {"location": (45, 10), "refill_amount": 15, "cooldown": 3}],
    }


def c4_tight():
    """C4 with less fluid, smaller refills, longer cooldowns and two extra caches."""
    return {
        "map": _c4_grid(), "heights": _c4_heights(),
        "spiderman": {"starting_location": (0, 0), "starting_web_fluid": 30, "max_web_fluid": 45,
                      "swing_range": 4, "villain_damage": 8},
        "villains": {"Venom": _col(5, 0, 9), "Carnage": _row(45, 20, 29),
                     "Sandman": _col(44, 0, 9), "Mysterio": _row(15, 0, 11)},
        "web_caches": [{"location": (5, 5), "refill_amount": 25, "cooldown": 6},
                       {"location": (16, 30), "refill_amount": 25, "cooldown": 6},
                       {"location": (40, 40), "refill_amount": 25, "cooldown": 6},
                       {"location": (45, 10), "refill_amount": 15, "cooldown": 4},
                       {"location": (25, 10), "refill_amount": 20, "cooldown": 5},
                       {"location": (8, 45), "refill_amount": 20, "cooldown": 5},
                       {"location": (28, 30), "refill_amount": 25, "cooldown": 6},
                       {"location": (40, 20), "refill_amount": 20, "cooldown": 5}],
    }


def big_city(n, seed, fluid, max_fluid, refill, cooldown, spacing=20):
    """n x n city: random building blocks, 4 villain patrols, D in the far corner,
    caches on a grid every `spacing` cells (so each hop between caches is ~spacing swings
    of cost; max_fluid must be a bit above 2 * spacing / ... to make it solvable)."""
    rng = random.Random(seed)
    grid = [['P'] * n for _ in range(n)]
    for _ in range(n * n // 40):
        r, c = rng.randrange(n), rng.randrange(n)
        for i in range(r, min(n, r + rng.randint(2, 5))):
            for j in range(c, min(n, c + rng.randint(2, 5))):
                grid[i][j] = 'I'
    q = n // 4
    villains = {"a": _row(q, 0, q), "b": _col(3 * q, q, 2 * q + 2),
                "c": _row(3 * q, 2 * q, 3 * q - 3), "d": _col(q, 2 * q, 3 * q)}
    half = spacing // 2
    caches = [{"location": (i, j), "refill_amount": refill, "cooldown": cooldown}
              for i in range(half, n, spacing) for j in range(half, n, spacing)]
    keep = {(0, 0), (n - 1, n - 1)} | {x for p in villains.values() for x in p} | \
           {c["location"] for c in caches}
    # keep row 0 and the last column free too, so the map is connected
    keep |= {(0, j) for j in range(n)} | {(i, n - 1) for i in range(n)}
    for i, j in keep:
        grid[i][j] = 'P'
    grid[n - 1][n - 1] = 'D'
    return {
        "map": grid,
        "heights": [[(i // 10 + j // 10) % 4 for j in range(n)] for i in range(n)],
        "spiderman": {"starting_location": (0, 0), "starting_web_fluid": fluid,
                      "max_web_fluid": max_fluid, "swing_range": 5, "villain_damage": 8},
        "villains": villains,
        "web_caches": caches,
    }


def trap(n):
    """Unsolvable, but H2 cannot see it: the only tile next to D holds a villain
    whose damage is larger than any fluid. The search has to exhaust the state space."""
    g = big_city(n, seed=7, fluid=50, max_fluid=50, refill=30, cooldown=3)
    grid = g["map"]
    grid[n - 1][n - 2] = 'I'          # blocks every swing into D along the last row
    grid[n - 3][n - 1] = 'I'          # blocks every swing into D along the last column except from (n-2, n-1)
    g["villains"]["guard"] = [(n - 2, n - 1)]
    g["spiderman"]["villain_damage"] = 100
    return g


BENCHMARKS = {
    "c4_big_P": c4_big_P,
    "c4_tight": c4_tight,
    "city80": lambda: big_city(80, seed=1, fluid=50, max_fluid=50, refill=35, cooldown=5),
    "city80_tight": lambda: big_city(80, seed=1, fluid=32, max_fluid=32, refill=25, cooldown=6),
    "trap25": lambda: trap(25),
    "trap50": lambda: trap(50),
}


def run_one(name):
    import ex1
    import search
    import tests_local as T
    game = BENCHMARKS[name]()
    t0 = time.time()
    p = ex1.create_spiderman_problem(game)
    t1 = time.time()
    calls = [0]
    real = p._successors

    def counted(state):
        calls[0] += 1
        return real(state)
    p._successors = counted
    node = ex1.astar_search(p, p.h)
    t2 = time.time()
    plan = None if node is None else [n.action for n in node.path()[1:]]
    verdict = T.validate(game, plan)[1] if plan else "-"
    print("%-13s | %dx%d | P=%5d | caches=%d | h(root)=%s | len=%s | expanded=%8d | "
          "constructor %.2fs | search %.2fs | total %.2fs | %s"
          % (name, p.H, p.W, p.P, len(p.cd_len), p.h(search.Node(p.initial)),
             None if plan is None else len(plan), calls[0], t1 - t0, t2 - t1, t2 - t0, verdict))


def part_a():
    import check
    from problems import comp_problems
    print("Part A: check.check_problem on comp_problems (constructor included, 60 s timeout)")
    for i, game in enumerate(comp_problems, 1):
        length, dt, sol = check.check_problem(game, 60)
        warn = check.format_warnings(sol) if sol else []
        print("  C%d: length %s, %.2fs %s" % (i, length, dt, warn or ""))


def part_b():
    print("Part B: hard maps, each in its own process, 60 s limit")
    for name in BENCHMARKS:
        try:
            out = subprocess.run([sys.executable, __file__, name],
                                 capture_output=True, text=True, timeout=60)
            print("  " + (out.stdout.strip() or out.stderr.strip()[-800:]), flush=True)
        except subprocess.TimeoutExpired:
            print("  %-13s | TIMEOUT (> 60 s)" % name, flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_one(sys.argv[1])
    else:
        part_a()
        part_b()
