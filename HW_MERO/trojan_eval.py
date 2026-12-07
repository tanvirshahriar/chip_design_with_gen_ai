"""
Trojan coverage evaluation for the MERO reproduction.

The paper measures two metrics over a large population of randomly sampled
Trojans:
  - Trigger coverage : fraction of Trojans whose trigger condition is
                       excited by at least one test vector.
  - Trojan coverage  : fraction additionally observable at a primary output.

The paper justifies/propagates Trojans with Synopsys TetraMAX (commercial).
That tool is unavailable, so this is an OPEN-SOURCE SUBSTITUTE built on the
bit-parallel simulator in mero.py:

  Trojan model (standard combinational trigger+payload, Fig. 1 of the paper):
    * trigger = a set of `trigger_size` rare nodes, each required at its rare
      value (triggers are drawn only from the rare set, as in the paper);
    * payload = one internal net that the Trojan inverts when triggered.
    A test vector EXCITES the trigger if it drives all trigger nodes to their
    rare values. The Trojan is DETECTED (observable) if, for some exciting
    vector, inverting the payload net changes a primary output.

The interface is deliberately decoupled: anyone with TetraMAX (or another
coverage engine) can replace `trojan_coverage()` and feed the same MERO test
set produced by mero.py to get end-to-end results on their own flow.

====TANVIR NEW==== whole file.
"""
import argparse
import csv
import os
import random
import time

import mero


def pack_tests(inputs, tests):
    """Pack a list of test vectors into one int per input (width = #tests)."""
    width = len(tests)
    cols = {name: 0 for name in inputs}
    for j, v in enumerate(tests):
        for name in inputs:
            if v[name]:
                cols[name] |= (1 << j)
    return cols, width


def sample_trojans(rare, gates, order, inputs, q, trigger_size, rng):
    """Sample q Trojans: trigger = subset of rare nodes at rare values,
    payload = a random gate net (observable candidate)."""
    rare_names = list(rare.keys())
    gate_names = list(gates.keys())
    trojans = []
    for _ in range(q):
        k = min(trigger_size, len(rare_names))
        trig = rng.sample(rare_names, k)
        payload = rng.choice(gate_names)
        trojans.append((trig, payload))
    return trojans


def _po_signature(val, outputs, width):
    """Return list of width-bit ints, one per primary output."""
    return [val[o] for o in outputs]


def trojan_coverage(inputs, outputs, gates, order, rare, tests, trojans):
    """Return (trigger_cov, trojan_cov) for a test set over the Trojan sample."""
    if not tests:
        return 0.0, 0.0
    cols, width = pack_tests(inputs, tests)
    val = mero.simulate(inputs, gates, order, cols, width)
    mask_all = (1 << width) - 1

    # satisfied mask per rare node (bit j set iff node at rare value in test j)
    sat = {}
    for name, rv in rare.items():
        sat[name] = val[name] if rv == 1 else (~val[name]) & mask_all

    golden_po = _po_signature(val, outputs, width)

    # observability of a payload net = does inverting it change any PO,
    # per test vector. Precompute only for payload nets actually sampled.
    needed_payloads = {p for _t, p in trojans}
    obs_cache = {}
    for p in needed_payloads:
        v2 = dict(val)
        v2[p] = (~v2[p]) & mask_all
        # re-evaluate only nodes downstream of p (recompute all in order; simple
        # and fast enough — order is already topological)
        for name in order:
            gtype, fins = gates[name]
            if name == p:
                continue
            if gtype == "not":
                v2[name] = (~v2[fins[0]]) & mask_all
            elif gtype in ("buf", "buff"):
                v2[name] = v2[fins[0]]
            elif gtype == "and":
                r = mask_all
                for fin in fins:
                    r &= v2[fin]
                v2[name] = r
            elif gtype == "nand":
                r = mask_all
                for fin in fins:
                    r &= v2[fin]
                v2[name] = (~r) & mask_all
            elif gtype == "or":
                r = 0
                for fin in fins:
                    r |= v2[fin]
                v2[name] = r
            elif gtype == "nor":
                r = 0
                for fin in fins:
                    r |= v2[fin]
                v2[name] = (~r) & mask_all
            elif gtype == "xor":
                r = 0
                for fin in fins:
                    r ^= v2[fin]
                v2[name] = r
            elif gtype == "xnor":
                r = 0
                for fin in fins:
                    r ^= v2[fin]
                v2[name] = (~r) & mask_all
        diff = 0
        for o, g in zip(outputs, golden_po):
            diff |= (v2[o] ^ g)
        obs_cache[p] = diff & mask_all

    triggered = 0
    detected = 0
    for trig, payload in trojans:
        m = mask_all
        for node in trig:
            m &= sat[node]
        if m:
            triggered += 1
            if m & obs_cache[payload]:
                detected += 1
    n = len(trojans)
    return triggered / n, detected / n


def main():
    ap = argparse.ArgumentParser(description="MERO vs random Trojan coverage")
    ap.add_argument("--in", dest="infile", required=True)
    ap.add_argument("--theta", type=float, default=0.2)
    ap.add_argument("--N", type=int, default=10)
    ap.add_argument("--random-pool", type=int, default=1000)
    ap.add_argument("--prob-vectors", type=int, default=50000)
    ap.add_argument("--trojans", type=int, default=1000)
    ap.add_argument("--trigger-size", type=int, default=4)
    ap.add_argument("--ref-random", type=int, default=100000,
                    help="reference random test length for reduction metric")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--label", default=None)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    inputs, outputs, gates, order = mero.parse_bench(args.infile)
    bench = args.label or os.path.basename(args.infile).replace(".bench", "")

    rare = mero.find_rare_nodes(inputs, outputs, gates, order,
                                args.theta, args.prob_vectors, rng)

    t0 = time.time()
    mero_tests, stats = mero.mero_generate(inputs, outputs, gates, order,
                                           rare, args.N, args.random_pool, rng)
    t_gen = time.time() - t0

    # Trojan sample (shared by both test sets)
    trojans = sample_trojans(rare, gates, order, inputs,
                             args.trojans, args.trigger_size, rng)

    m_trig, m_troj = trojan_coverage(inputs, outputs, gates, order,
                                     rare, mero_tests, trojans)

    # random baseline of the SAME length
    rand_tests = [{name: rng.getrandbits(1) for name in inputs}
                  for _ in range(len(mero_tests))]
    r_trig, r_troj = trojan_coverage(inputs, outputs, gates, order,
                                     rare, rand_tests, trojans)

    reduction = (args.ref_random - len(mero_tests)) / args.ref_random * 100.0

    print("bench            :", bench)
    print("rare nodes       :", stats["n_rare"])
    print("MERO test length :", len(mero_tests),
          "(%.2f%% shorter than %d random)" % (reduction, args.ref_random))
    print("trigger cov MERO :", "%.3f" % m_trig, " random(same len):", "%.3f" % r_trig)
    print("trojan  cov MERO :", "%.3f" % m_troj, " random(same len):", "%.3f" % r_troj)
    print("gen time         : %.2fs" % t_gen)

    if args.csv:
        new = not os.path.exists(args.csv)
        with open(args.csv, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["bench", "inputs", "gates", "rare_nodes",
                            "mero_tests", "test_len_reduction_pct",
                            "trig_cov_mero", "trig_cov_random",
                            "troj_cov_mero", "troj_cov_random",
                            "N", "theta", "trojans", "trigger_size",
                            "gen_time_s"])
            w.writerow([bench, len(inputs), len(gates), stats["n_rare"],
                        len(mero_tests), "%.2f" % reduction,
                        "%.3f" % m_trig, "%.3f" % r_trig,
                        "%.3f" % m_troj, "%.3f" % r_troj,
                        args.N, args.theta, args.trojans, args.trigger_size,
                        "%.2f" % t_gen])


if __name__ == "__main__":
    main()
