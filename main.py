"""Futoshiki Blitz solver.

Bitmask domains + queue propagation:
  * singleton elimination across row/column peers,
  * hidden singles via per-unit value counts,
  * inequality bound trimming through empty cells,
  * longest-chain initial bounds,
  * MRV branching (degree tie-break), state copied per branch.
Reads /input/<id>.in -> /output/<id>.out in grading; stdin -> stdout locally.
Hot paths avoid method calls: mask facts (popcount, value bits, bound-keep
masks, bit index) are precomputed 256-entry tables, counts use a fixed
stride of 8 so a hidden-single queue entry is its own counts index, and
the shrink bookkeeping is inlined at each propagation site.
"""
import os
import sys

# --- mask tables (masks are < 256 because N <= 8) ---
POP = [bin(i).count("1") for i in range(256)]
BITV = [0] * 256          # lone bit -> value index (bit 1<<(v) -> v)
for _v in range(8):
    BITV[1 << _v] = _v
BITS = [tuple(1 << v for v in range(8) if i >> v & 1) for i in range(256)]
# KEEP_HI[mask]: values greater than mask's minimum (for the larger cell)
# KEEP_LO[mask]: values smaller than mask's maximum (for the smaller cell)
KEEP_HI = [0] * 256
KEEP_LO = [0] * 256
for _i in range(1, 256):
    _vmin = BITV[_i & -_i] + 1        # smallest possible value
    _vmax = _i.bit_length()           # largest possible value
    KEEP_HI[_i] = 0xFF ^ ((1 << _vmin) - 1)
    KEEP_LO[_i] = (1 << (_vmax - 1)) - 1
DIGIT = bytes.maketrans(b"012345678", bytes(range(9)))

_TABLES = {}


def tables(n):
    t = _TABLES.get(n)
    if t is not None:
        return t
    m = n * n
    peers = []
    for i in range(m):
        r, c = divmod(i, n)
        ps = [r * n + cc for cc in range(n) if cc != c]
        ps += [rr * n + c for rr in range(n) if rr != r]
        peers.append(tuple(ps))
    units = []
    for r in range(n):
        units.append(tuple(r * n + c for c in range(n)))
    for c in range(n):
        units.append(tuple(r * n + c for r in range(n)))
    # counts index bases (stride 8): row unit r -> r<<3, col unit -> (n+c)<<3
    rowbase = [(i // n) << 3 for i in range(m)]
    colbase = [(n + i % n) << 3 for i in range(m)]
    # output row template "0 0 0 ...\n"; digit slots at even offsets
    template = bytearray(b"0 " * n)
    template[-1] = 10
    t = (peers, units, rowbase, colbase, bytes(template))
    _TABLES[n] = t
    return t


def solve(n, givens, ineq):
    """givens: sequence of M ints (0 = empty). ineq: list of (lo, hi) cells.
    Returns list of M singleton masks, or None if unsatisfiable."""
    m = n * n
    full = (1 << n) - 1
    peers, units, rowbase, colbase, _ = tables(n)

    less = [[] for _ in range(m)]     # less[i]: cells that must exceed i
    greater = [[] for _ in range(m)]  # greater[i]: cells that must be below i
    for a, b in ineq:
        less[a].append(b)
        greater[b].append(a)
    degree = [len(less[i]) + len(greater[i]) for i in range(m)]

    # Longest inequality chains below/above each cell -> initial bounds,
    # by relaxation over the clue list (chains are short; graph is a DAG
    # for any solvable puzzle).
    down = [0] * m
    up = [0] * m
    for _ in range(n):
        changed = False
        for a, b in ineq:
            if down[a] + 1 > down[b]:
                down[b] = down[a] + 1
                changed = True
            if up[b] + 1 > up[a]:
                up[a] = up[b] + 1
                changed = True
        if not changed:
            break

    masks = [0] * m
    for i in range(m):
        if down[i] + up[i] >= n:
            return None
        masks[i] = full & (((1 << (n - up[i])) - 1) ^ ((1 << down[i]) - 1))
        g = givens[i]
        if g:
            bit = 1 << (g - 1)
            if not masks[i] & bit:
                return None
            masks[i] = bit

    # counts[(unit<<3) + v] = cells in unit whose mask contains value v+1
    counts = [0] * (16 * n)
    bitv = BITV
    for i in range(m):
        rb = rowbase[i]
        cb = colbase[i]
        mm = masks[i]
        while mm:
            bit = mm & -mm
            v = bitv[bit]
            counts[rb + v] += 1
            counts[cb + v] += 1
            mm ^= bit

    pop = POP
    keep_hi_t = KEEP_HI
    keep_lo_t = KEEP_LO

    def propagate(masks, counts, stack, hs, first_i, first_mask):
        """Drain propagation queues. If first_i >= 0, first shrink that
        cell to first_mask. stack: changed cells. hs: counts indexes
        whose value may be a hidden single. False on contradiction.
        The shrink bookkeeping (counts decrement, hidden-single queueing)
        is inlined at every site; callers guarantee the mask changes."""
        inq = bytearray(m)
        for _i in stack:
            inq[_i] = 1
        sapp = stack.append
        spop = stack.pop
        happ = hs.append
        hpop = hs.pop
        if first_i >= 0:
            i = first_i
            old = masks[i]
            masks[i] = first_mask
            removed = old ^ first_mask
            rb = rowbase[i]
            cb = colbase[i]
            while removed:
                bit = removed & -removed
                v = bitv[bit]
                c = counts[rb + v] - 1
                counts[rb + v] = c
                if c == 0:
                    return False
                if c == 1:
                    happ(rb + v)
                c = counts[cb + v] - 1
                counts[cb + v] = c
                if c == 0:
                    return False
                if c == 1:
                    happ(cb + v)
                removed ^= bit
            if not inq[i]:
                inq[i] = 1
                sapp(i)
        while stack or hs:
            while hs:
                code = hpop()
                if counts[code] != 1:
                    continue
                v = code & 7
                bit = 1 << v
                for i in units[code >> 3]:
                    mi = masks[i]
                    if mi & bit:
                        if mi != bit:
                            masks[i] = bit
                            removed = mi ^ bit
                            rb = rowbase[i]
                            cb = colbase[i]
                            while removed:
                                b = removed & -removed
                                vv = bitv[b]
                                c = counts[rb + vv] - 1
                                counts[rb + vv] = c
                                if c == 0:
                                    return False
                                if c == 1:
                                    happ(rb + vv)
                                c = counts[cb + vv] - 1
                                counts[cb + vv] = c
                                if c == 0:
                                    return False
                                if c == 1:
                                    happ(cb + vv)
                                removed ^= b
                            if not inq[i]:
                                inq[i] = 1
                                sapp(i)
                        break
            while stack:
                i = spop()
                inq[i] = 0
                mi = masks[i]
                if pop[mi] == 2:
                    # naked pair: a unit mate with the same 2-mask evicts
                    # both values from the rest of that unit
                    for u in (units[rowbase[i] >> 3], units[colbase[i] >> 3]):
                        mate = -1
                        for j in u:
                            if j != i and masks[j] == mi:
                                mate = j
                                break
                        if mate < 0:
                            continue
                        for j in u:
                            if j == i or j == mate:
                                continue
                            mj = masks[j]
                            if mj & mi:
                                new = mj & ~mi
                                if not new:
                                    return False
                                masks[j] = new
                                removed = mj ^ new
                                rb = rowbase[j]
                                cb = colbase[j]
                                while removed:
                                    b = removed & -removed
                                    v = bitv[b]
                                    c = counts[rb + v] - 1
                                    counts[rb + v] = c
                                    if c == 0:
                                        return False
                                    if c == 1:
                                        happ(rb + v)
                                    c = counts[cb + v] - 1
                                    counts[cb + v] = c
                                    if c == 0:
                                        return False
                                    if c == 1:
                                        happ(cb + v)
                                    removed ^= b
                                if not inq[j]:
                                    inq[j] = 1
                                    sapp(j)
                if mi & (mi - 1) == 0:
                    v = bitv[mi]
                    for p in peers[i]:
                        mp = masks[p]
                        if mp & mi:
                            new = mp ^ mi
                            if not new:
                                return False
                            masks[p] = new
                            rb = rowbase[p]
                            cb = colbase[p]
                            c = counts[rb + v] - 1
                            counts[rb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(rb + v)
                            c = counts[cb + v] - 1
                            counts[cb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(cb + v)
                            if not inq[p]:
                                inq[p] = 1
                                sapp(p)
                keep = keep_hi_t[mi] if less[i] else 0
                for j in less[i]:
                    mj = masks[j]
                    new = mj & keep
                    if new != mj:
                        if not new:
                            return False
                        masks[j] = new
                        removed = mj ^ new
                        rb = rowbase[j]
                        cb = colbase[j]
                        while removed:
                            b = removed & -removed
                            v = bitv[b]
                            c = counts[rb + v] - 1
                            counts[rb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(rb + v)
                            c = counts[cb + v] - 1
                            counts[cb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(cb + v)
                            removed ^= b
                        if not inq[j]:
                            inq[j] = 1
                            sapp(j)
                keep = keep_lo_t[mi] if greater[i] else 0
                for j in greater[i]:
                    mj = masks[j]
                    new = mj & keep
                    if new != mj:
                        if not new:
                            return False
                        masks[j] = new
                        removed = mj ^ new
                        rb = rowbase[j]
                        cb = colbase[j]
                        while removed:
                            b = removed & -removed
                            v = bitv[b]
                            c = counts[rb + v] - 1
                            counts[rb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(rb + v)
                            c = counts[cb + v] - 1
                            counts[cb + v] = c
                            if c == 0:
                                return False
                            if c == 1:
                                happ(cb + v)
                            removed ^= b
                        if not inq[j]:
                            inq[j] = 1
                            sapp(j)
                if hs:
                    break
        return True

    hs = [code for code in range(16 * n)
          if counts[code] == 1 and (code & 7) < n]
    if not propagate(masks, counts, list(range(m)), hs, -1, 0):
        return None

    def search(masks, counts):
        best = -1
        best_cnt = 99
        best_deg = -1
        for i, mi in enumerate(masks):
            c = pop[mi]
            if c > 1 and (c < best_cnt or
                          (c == best_cnt and degree[i] > best_deg)):
                best = i
                best_cnt = c
                best_deg = degree[i]
                if c == 2 and best_deg >= 4:
                    break
        if best < 0:
            return masks
        for bit in BITS[masks[best]]:
            m2 = masks[:]
            c2 = counts[:]
            if propagate(m2, c2, [], [], best, bit):
                got = search(m2, c2)
                if got is not None:
                    return got
        return None

    return search(masks, counts)


def run(data):
    lines = data.split(b"\n")
    if not lines or not lines[0]:
        return b""
    t = int(lines[0])
    pos = 1
    out = bytearray()
    digit = DIGIT
    for _ in range(t):
        head = lines[pos].split()
        pos += 1
        n = int(head[0])
        k = int(head[1])
        givens = bytearray()
        for _ in range(n):
            givens += lines[pos][::2].translate(digit)
            pos += 1
        ineq = []
        for _ in range(k):
            d = lines[pos][::2].translate(digit)
            pos += 1
            ineq.append((d[0] * n + d[1], d[2] * n + d[3]))
        masks = solve(n, givens, ineq)
        template = tables(n)[4]
        for r in range(n):
            row = bytearray(template)
            base = r * n
            for c in range(n):
                row[c + c] = 48 + masks[base + c].bit_length()
            out += row
    return bytes(out)


def main():
    in_dir = "/input"
    name = None
    if os.path.isdir(in_dir):
        for entry in os.listdir(in_dir):
            if entry.endswith(".in"):
                name = entry
                break
    if name is not None:
        with open(os.path.join(in_dir, name), "rb") as f:
            data = f.read()
        result = run(data)
        os.makedirs("/output", exist_ok=True)
        with open(os.path.join("/output", name[:-3] + ".out"), "wb") as f:
            f.write(result)
    else:
        sys.stdout.buffer.write(run(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
