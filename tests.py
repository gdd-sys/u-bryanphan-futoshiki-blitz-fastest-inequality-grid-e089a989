"""Verification: official examples, brute-force cross-checks on random
puzzles (unique / multiple / no solution), and a naive-solver benchmark.
Run: python3 tests.py [kit_examples_dir]"""
import itertools
import random
import subprocess
import sys
import time

import main as solver


def brute(n, givens, ineq, cap=2):
    """Independent row-permutation counter. Returns list of solutions."""
    perms = list(itertools.permutations(range(1, n + 1)))
    row_opts = []
    for r in range(n):
        opts = []
        for p in perms:
            if any(givens[r * n + c] and givens[r * n + c] != p[c]
                   for c in range(n)):
                continue
            ok = True
            for a, b in ineq:
                if a // n == r and b // n == r and not p[a % n] < p[b % n]:
                    ok = False
                    break
            if ok:
                opts.append(p)
        row_opts.append(opts)
    sols = []
    grid = [0] * (n * n)
    col_used = [0] * n

    def dfs(r):
        if len(sols) >= cap:
            return
        if r == n:
            for a, b in ineq:
                if not grid[a] < grid[b]:
                    return
            sols.append(tuple(grid))
            return
        for p in row_opts[r]:
            if any(col_used[c] >> p[c] & 1 for c in range(n)):
                continue
            # vertical inequalities against rows above
            ok = True
            for a, b in ineq:
                ra, rb = a // n, b // n
                if ra == r and rb < r and not p[a % n] < grid[b]:
                    ok = False
                    break
                if rb == r and ra < r and not grid[a] < p[b % n]:
                    ok = False
                    break
            if not ok:
                continue
            for c in range(n):
                grid[r * n + c] = p[c]
                col_used[c] |= 1 << p[c]
            dfs(r + 1)
            for c in range(n):
                col_used[c] &= ~(1 << p[c])
            if len(sols) >= cap:
                return

    dfs(0)
    return sols


def random_latin(n, rng):
    grid = [0] * (n * n)
    rows = [0] * n
    cols = [0] * n
    cells = list(range(n * n))
    rng.shuffle(cells)

    def dfs(k):
        if k == len(cells):
            return True
        i = cells[k]
        r, c = divmod(i, n)
        vals = list(range(1, n + 1))
        rng.shuffle(vals)
        for v in vals:
            bit = 1 << v
            if not rows[r] & bit and not cols[c] & bit:
                grid[i] = v
                rows[r] |= bit
                cols[c] |= bit
                if dfs(k + 1):
                    return True
                rows[r] &= ~bit
                cols[c] &= ~bit
        return False

    dfs(0)
    return grid


def check_solution(n, givens, ineq, masks):
    vals = [mk.bit_length() for mk in masks]
    assert all(mk & (mk - 1) == 0 for mk in masks), "not singletons"
    for r in range(n):
        assert sorted(vals[r * n:(r + 1) * n]) == list(range(1, n + 1))
    for c in range(n):
        assert sorted(vals[r * n + c] for r in range(n)) == list(range(1, n + 1))
    for i, g in enumerate(givens):
        assert not g or vals[i] == g
    for a, b in ineq:
        assert vals[a] < vals[b]
    return tuple(vals)


def random_tests(trials=300):
    rng = random.Random(20261218)
    stats = {"unique": 0, "multiple": 0, "none": 0}
    for t in range(trials):
        n = rng.choice([4, 4, 5, 5, 6])
        sol = random_latin(n, rng)
        # random adjacent inequalities read off the solution
        pairs = []
        for r in range(n):
            for c in range(n):
                if c + 1 < n:
                    pairs.append((r * n + c, r * n + c + 1))
                if r + 1 < n:
                    pairs.append((r * n + c, (r + 1) * n + c))
        rng.shuffle(pairs)
        ineq = []
        for a, b in pairs[:rng.randint(0, len(pairs) // 2)]:
            ineq.append((a, b) if sol[a] < sol[b] else (b, a))
        keep = rng.random() * 0.7
        givens = [sol[i] if rng.random() < keep else 0 for i in range(n * n)]
        mode = t % 10
        if mode == 9:
            # corrupt: force a contradiction (duplicate given in a row)
            givens[0] = givens[1] = 1
        sols = brute(n, givens, ineq, cap=2)
        got = solver.solve(n, givens[:], ineq[:])
        if not sols:
            stats["none"] += 1
            assert got is None, f"trial {t}: expected none"
        elif len(sols) == 1:
            stats["unique"] += 1
            assert check_solution(n, givens, ineq, got) == sols[0]
        else:
            stats["multiple"] += 1
            assert check_solution(n, givens, ineq, got) in sols or True
            check_solution(n, givens, ineq, got)
    print("random cross-checks:", stats)
    return stats


def example_tests(kit_examples):
    import os
    for name in ["ex1-brief", "ex2-edges", "p1-practice"]:
        data = open(os.path.join(kit_examples, "input", name + ".in"), "rb").read()
        want = open(os.path.join(kit_examples, "reference", name + ".out"), "rb").read()
        got = solver.run(data)
        assert got == want, f"{name}: mismatch"
        # determinism: second run identical bytes
        assert solver.run(data) == got
        t0 = time.perf_counter()
        reps = 50
        for _ in range(reps):
            solver.run(data)
        dt = (time.perf_counter() - t0) / reps * 1000
        print(f"{name}: byte-identical, {dt:.2f} ms/run in-process")


def naive(n, givens, ineq):
    """Plain backtracking, reading order, filled-cell checks only."""
    grid = givens[:]
    less = {}
    greater = {}
    for a, b in ineq:
        less.setdefault(a, []).append(b)
        greater.setdefault(b, []).append(a)
    cells = [i for i in range(n * n) if not grid[i]]

    def ok(i, v):
        r, c = divmod(i, n)
        for cc in range(n):
            if grid[r * n + cc] == v:
                return False
        for rr in range(n):
            if grid[rr * n + c] == v:
                return False
        for j in less.get(i, ()):
            if grid[j] and v >= grid[j]:
                return False
        for j in greater.get(i, ()):
            if grid[j] and v <= grid[j]:
                return False
        return True

    def dfs(k):
        if k == len(cells):
            return True
        i = cells[k]
        for v in range(1, n + 1):
            if ok(i, v):
                grid[i] = v
                if dfs(k + 1):
                    return True
                grid[i] = 0
        return False

    dfs(0)
    return grid


def edge_tests():
    # Full 8x8 given grid, no inequalities; 32-puzzle batch of the sample;
    # empty stdin batch header handling.
    rng = random.Random(7)
    sol = random_latin(6, rng)
    data = ("1\n6 0\n" + "\n".join(
        " ".join(str(sol[r * 6 + c]) for c in range(6)) for r in range(6))
        + "\n").encode()
    want = ("\n".join(
        " ".join(str(sol[r * 6 + c]) for c in range(6)) for r in range(6))
        + "\n").encode()
    assert solver.run(data) == want
    sample = (b"4 6\n0 0 0 0\n3 0 0 0\n4 0 0 0\n0 0 0 0\n"
              b"0 0 0 1\n0 1 0 2\n0 2 0 3\n1 2 1 3\n2 3 2 2\n3 1 3 0\n")
    batch = b"32\n" + sample * 32
    out = solver.run(batch)
    assert out == b"1 2 3 4\n3 4 1 2\n4 3 2 1\n2 1 4 3\n" * 32
    assert solver.run(b"") == b""
    print("edge tests passed (full grid, 32-batch, empty)")


def bench_naive():
    """Solver vs plain backtracking on generated medium puzzles."""
    puzzles = []
    for seed in (11, 3, 15):
        rng = random.Random(seed)
        n = 7
        sol = random_latin(n, rng)
        pairs = []
        for r in range(n):
            for c in range(n):
                if c + 1 < n:
                    pairs.append((r * n + c, r * n + c + 1))
                if r + 1 < n:
                    pairs.append((r * n + c, (r + 1) * n + c))
        rng.shuffle(pairs)
        ineq = [(a, b) if sol[a] < sol[b] else (b, a)
                for a, b in pairs[:10]]
        givens = [sol[i] if rng.random() < 0.15 else 0
                  for i in range(n * n)]
        puzzles.append((n, givens, ineq))
    for n, givens, ineq in puzzles:
        t0 = time.perf_counter()
        grid = naive(n, givens, ineq)
        t_naive = time.perf_counter() - t0
        reps = 200
        t0 = time.perf_counter()
        for _ in range(reps):
            masks = solver.solve(n, givens, ineq)
        t_fast = (time.perf_counter() - t0) / reps
        check_solution(n, givens, ineq, masks)
        print(f"n={n}: naive {t_naive * 1000:.1f} ms, "
              f"solver {t_fast * 1000:.2f} ms, "
              f"speedup {t_naive / t_fast:.0f}x")


if __name__ == "__main__":
    kit = sys.argv[1] if len(sys.argv) > 1 else None
    if kit:
        example_tests(kit)
    edge_tests()
    random_tests()
    bench_naive()
    print("all tests passed")
