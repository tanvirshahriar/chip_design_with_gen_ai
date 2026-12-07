"""
MERO: Multiple Excitation of Rare Occurrence.
Reproduction of Chakraborty, Wolff, Paul, Papachristou, Bhunia,
"MERO: A Statistical Approach for Hardware Trojan Detection", CHES 2009.

This module implements:
  - an ISCAS-85 .bench parser,
  - a bit-parallel logic simulator (Python big-ints, one bit per vector),
  - rare-node identification by signal-probability estimation (threshold theta),
  - the MERO Algorithm 1: N-detect test generation with greedy bit-flip refinement.

====TANVIR NEW==== whole file.

Run as a CLI to generate a MERO test set for one benchmark:
    python mero.py --in benchmarks/c432.bench --N 10 --theta 0.2 --random-pool 1000 \
                   --seed 7 --out mero_tests/c432.txt
"""
import argparse
import random
import time


# ----------------------------------------------------------------------------
# .bench parsing
# ----------------------------------------------------------------------------
def parse_bench(path):
    """Return (inputs, outputs, gates, order).

    inputs  : list of primary-input names, in file order
    outputs : list of primary-output names
    gates   : dict name -> (type, [fanin names]); type is lowercase
    order   : list of gate names in a valid evaluation (topological) order
    """
    inputs, outputs, gates = [], [], {}
    with open(path) as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("input(") or low.startswith("input "):
                inputs.append(line[line.index("(") + 1: line.rindex(")")].strip())
            elif low.startswith("output(") or low.startswith("output "):
                outputs.append(line[line.index("(") + 1: line.rindex(")")].strip())
            elif "=" in line:
                lhs, rhs = line.split("=", 1)
                name = lhs.strip()
                gtype = rhs[:rhs.index("(")].strip().lower()
                args = rhs[rhs.index("(") + 1: rhs.rindex(")")]
                fanins = [a.strip() for a in args.split(",") if a.strip()]
                gates[name] = (gtype, fanins)

    order = _topo_order(inputs, gates)
    return inputs, outputs, gates, order


def _topo_order(inputs, gates):
    """Iterative DFS topological sort of gate outputs."""
    ready = set(inputs)
    order = []
    temp_done = set()
    # iterative post-order over gate dependency graph
    for root in gates:
        if root in temp_done:
            continue
        stack = [(root, False)]
        while stack:
            node, expanded = stack.pop()
            if node in ready or node in temp_done:
                continue
            if expanded:
                temp_done.add(node)
                order.append(node)
                continue
            stack.append((node, True))
            for fin in gates[node][1]:
                if fin not in ready and fin not in temp_done:
                    stack.append((fin, False))
    return order


# ----------------------------------------------------------------------------
# Bit-parallel logic simulation
# ----------------------------------------------------------------------------
def simulate(inputs, gates, order, input_vals, width):
    """Evaluate the circuit with W=`width` vectors packed bitwise.

    input_vals : dict input-name -> int (width-bit), bit j = that input in vector j
    returns    : dict node-name -> int (width-bit) for all inputs and gates
    """
    mask = (1 << width) - 1
    val = dict(input_vals)
    for name in order:
        gtype, fins = gates[name]
        if gtype == "not":
            val[name] = (~val[fins[0]]) & mask
        elif gtype in ("buf", "buff"):
            val[name] = val[fins[0]]
        elif gtype == "and":
            r = mask
            for fin in fins:
                r &= val[fin]
            val[name] = r
        elif gtype == "nand":
            r = mask
            for fin in fins:
                r &= val[fin]
            val[name] = (~r) & mask
        elif gtype == "or":
            r = 0
            for fin in fins:
                r |= val[fin]
            val[name] = r
        elif gtype == "nor":
            r = 0
            for fin in fins:
                r |= val[fin]
            val[name] = (~r) & mask
        elif gtype == "xor":
            r = 0
            for fin in fins:
                r ^= val[fin]
            val[name] = r
        elif gtype == "xnor":
            r = 0
            for fin in fins:
                r ^= val[fin]
            val[name] = (~r) & mask
        else:
            raise ValueError("unknown gate type: %s" % gtype)
    return val


def random_input_cols(inputs, width, rng):
    """One random width-bit int per input."""
    return {name: rng.getrandbits(width) for name in inputs}


# ----------------------------------------------------------------------------
# Rare-node identification (signal probability, threshold theta)
# ----------------------------------------------------------------------------
def find_rare_nodes(inputs, outputs, gates, order, theta, n_prob, rng):
    """Estimate signal probability of every gate output over n_prob random
    vectors (bit-parallel) and return a dict rare_node -> rare_value.

    A node is rare if the probability of its minority value is <= theta;
    the rare value is that minority value (0 or 1).
    """
    # simulate n_prob random vectors, in chunks to keep int sizes sane
    counts = {name: 0 for name in gates}
    done = 0
    chunk = 4096
    while done < n_prob:
        w = min(chunk, n_prob - done)
        ivals = random_input_cols(inputs, w, rng)
        val = simulate(inputs, gates, order, ivals, w)
        for name in gates:
            counts[name] += val[name].bit_count()
        done += w

    rare = {}
    for name in gates:
        p1 = counts[name] / n_prob
        if p1 <= theta:
            rare[name] = 1          # being 1 is rare
        elif (1.0 - p1) <= theta:
            rare[name] = 0          # being 0 is rare
    return rare


# ----------------------------------------------------------------------------
# MERO Algorithm 1
# ----------------------------------------------------------------------------
def _satisfied_mask(val, rare, width):
    """For each rare node return a width-bit int: bit j set iff the node is at
    its rare value in vector j. Yields (name, mask)."""
    mask_all = (1 << width) - 1
    for name, rv in rare.items():
        m = val[name] if rv == 1 else (~val[name]) & mask_all
        yield name, m


def _cr_single(inputs, gates, order, vec_bits, rare):
    """Count of rare nodes satisfied by a single vector (width-1 sim).
    vec_bits: dict input-name -> 0/1."""
    val = simulate(inputs, gates, order, vec_bits, 1)
    c = 0
    for name, rv in rare.items():
        bit = val[name] & 1
        if bit == rv:
            c += 1
    return c


def _counts_from_val(val, rare, width):
    """Per-vector count of satisfied rare nodes, for a width-W simulation."""
    mask_all = (1 << width) - 1
    counts = [0] * width
    for name, rv in rare.items():
        m = val[name] if rv == 1 else (~val[name]) & mask_all
        while m:
            j = (m & -m).bit_length() - 1
            counts[j] += 1
            m &= m - 1
    return counts


def _refine(inputs, gates, order, v, rare, max_rounds):
    """Greedy bit-flip refinement, batched.

    Each round builds a width-(n+1) simulation: column 0 is the current vector
    v, and column i+1 is v with input i flipped. We then apply the single best
    improving flip and repeat (steepest ascent). This is the bit-parallel form
    of the paper's per-bit greedy refinement; see AGENT_LOG / README for the
    note on this deviation. Stops when no single flip improves the satisfied-
    rare count or after `max_rounds` rounds.
    """
    n = len(inputs)
    width = n + 1
    for _ in range(max_rounds):
        cols = {}
        for idx, name in enumerate(inputs):
            base = v[name]
            if base:
                col = 1                       # position 0 (current v)
                col |= (((1 << n) - 1) << 1)  # positions 1..n all 1
                col &= ~(1 << (idx + 1))      # flip this input in its column
            else:
                col = (1 << (idx + 1))        # only this input's column is 1
            cols[name] = col
        val = simulate(inputs, gates, order, cols, width)
        counts = _counts_from_val(val, rare, width)
        base_cr = counts[0]
        best_i, best_cr = -1, base_cr
        for i in range(n):
            if counts[i + 1] > best_cr:
                best_cr, best_i = counts[i + 1], i
        if best_i < 0:
            break
        v[inputs[best_i]] ^= 1
    return v


def mero_generate(inputs, outputs, gates, order, rare, N, pool_size, rng,
                  max_rounds=12):
    """MERO Algorithm 1.

    Returns (test_vectors, stats) where test_vectors is a list of dicts
    (input-name -> 0/1) and stats carries pool/coverage bookkeeping.
    """
    n_in = len(inputs)
    # --- build and score the random pool V (bit-parallel) ---
    pool = []
    done = 0
    chunk = 4096
    scores = []
    while done < pool_size:
        w = min(chunk, pool_size - done)
        ivals = random_input_cols(inputs, w, rng)
        val = simulate(inputs, gates, order, ivals, w)
        # per-vector satisfied count
        cr = [0] * w
        for _name, m in _satisfied_mask(val, rare, w):
            mm = m
            while mm:
                j = (mm & -mm).bit_length() - 1
                cr[j] += 1
                mm &= mm - 1
        for j in range(w):
            vec = {name: (ivals[name] >> j) & 1 for name in inputs}
            pool.append(vec)
            scores.append(cr[j])
        done += w

    # sort pool by decreasing satisfied-rare count
    pool = [v for _s, v in sorted(zip(scores, pool), key=lambda t: -t[0])]

    AR = {name: 0 for name in rare}
    RV = []
    for vec in pool:
        if all(AR[n] >= N for n in rare):
            break
        v = dict(vec)
        # greedy bit-flip refinement (bit-parallel steepest ascent)
        v = _refine(inputs, gates, order, v, rare, max_rounds)
        # update AR for rare nodes not yet hit N times
        val = simulate(inputs, gates, order, v, 1)
        improved = False
        for name, rv in rare.items():
            if AR[name] < N and (val[name] & 1) == rv:
                AR[name] += 1
                improved = True
        if improved:
            RV.append(v)

    covered = sum(1 for n in rare if AR[n] >= N)
    stats = {
        "n_rare": len(rare),
        "n_tests": len(RV),
        "pool_size": pool_size,
        "rare_nodes_hit_N": covered,
        "rare_coverage": covered / len(rare) if rare else 1.0,
    }
    return RV, stats


# ----------------------------------------------------------------------------
# I/O helpers
# ----------------------------------------------------------------------------
def write_tests(path, inputs, tests):
    with open(path, "w") as f:
        f.write("# inputs: " + " ".join(inputs) + "\n")
        for v in tests:
            f.write("".join(str(v[name]) for name in inputs) + "\n")


def read_tests(path, inputs):
    tests = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            tests.append({inputs[i]: int(b) for i, b in enumerate(line)})
    return tests


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="MERO test-pattern generation")
    ap.add_argument("--in", dest="infile", required=True)
    ap.add_argument("--out", dest="outfile", default=None)
    ap.add_argument("--theta", type=float, default=0.2)
    ap.add_argument("--N", type=int, default=10, help="N-detect target")
    ap.add_argument("--random-pool", type=int, default=1000)
    ap.add_argument("--prob-vectors", type=int, default=100000,
                    help="random vectors for signal-probability estimation")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    inputs, outputs, gates, order = parse_bench(args.infile)

    t0 = time.time()
    rare = find_rare_nodes(inputs, outputs, gates, order,
                           args.theta, args.prob_vectors, rng)
    t_rare = time.time() - t0

    t0 = time.time()
    tests, stats = mero_generate(inputs, outputs, gates, order,
                                 rare, args.N, args.random_pool, rng)
    t_gen = time.time() - t0

    if args.outfile:
        write_tests(args.outfile, inputs, tests)

    print("bench           :", args.infile)
    print("inputs/gates/out:", len(inputs), len(gates), len(outputs))
    print("theta / N       :", args.theta, "/", args.N)
    print("rare nodes      :", stats["n_rare"])
    print("rare cov (>=N)  : %.3f (%d/%d)" % (
        stats["rare_coverage"], stats["rare_nodes_hit_N"], stats["n_rare"]))
    print("MERO test length:", stats["n_tests"], "(from pool %d)" % args.random_pool)
    print("time rare/gen   : %.2fs / %.2fs" % (t_rare, t_gen))


if __name__ == "__main__":
    main()
