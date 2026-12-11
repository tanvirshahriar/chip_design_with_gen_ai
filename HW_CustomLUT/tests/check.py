#!/usr/bin/env python3
"""
Checker for redacted netlists (independent of lut_obf.py).

  B1  correct bitstream => redacted == golden   (SAT miter, PySAT)
  B2  wrong bitstreams  => outputs corrupted     (100 keys x 2000 patterns)
  B3  no combinational loop added                (topological sort)
  B4  config bits are the new primary inputs, key.json correct_key matches

Sequential circuits use the full-scan view: DFF Q = input, DFF D = output.

  python tests/check.py --golden g.bench --redacted r.bench --key key.json [--csv results.csv]
Prints "RESULT: PASS" or "RESULT: FAIL".
"""
import argparse
import csv
import json
import os
import random
import sys
from collections import deque

from pysat.formula import IDPool
from pysat.solvers import Solver


def parse(path):
    ins, outs, gates = [], [], {}
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        up = line.upper()
        if up.startswith("INPUT"):
            ins.append(line[line.index("(") + 1:line.rindex(")")].strip())
        elif up.startswith("OUTPUT"):
            outs.append(line[line.index("(") + 1:line.rindex(")")].strip())
        elif "=" in line:
            l, r = line.split("=", 1)
            t = r[:r.index("(")].strip().upper()
            gates[l.strip()] = (t, [x.strip() for x in r[r.index("(") + 1:r.rindex(")")].split(",") if x.strip()])
    return ins, outs, gates


def comb_view(ins, outs, gates):
    """Inputs = PIs + DFF Q; outputs = POs + DFF D (named by the DFF)."""
    dffs = [g for g, (t, _) in gates.items() if t == "DFF"]
    cins = ins + dffs
    couts = [(o, o) for o in outs] + [("D:" + d, gates[d][1][0]) for d in dffs]
    comb = {g: v for g, v in gates.items() if v[0] != "DFF"}
    return cins, couts, comb


def topo(cins, comb):
    """Return a topological order, or None if there is a combinational loop."""
    indeg, fo = {}, {}
    for g, (_t, fins) in comb.items():
        indeg[g] = sum(1 for f in fins if f in comb)
        for f in fins:
            if f in comb:
                fo.setdefault(f, []).append(g)
    q = deque(g for g, d in indeg.items() if d == 0)
    order = []
    while q:
        g = q.popleft()
        order.append(g)
        for s in fo.get(g, []):
            indeg[s] -= 1
            if indeg[s] == 0:
                q.append(s)
    return order if len(order) == len(comb) else None


def sim(order, comb, vals, mask):
    v = dict(vals)
    for g in order:
        t, fins = comb[g]
        a = [v[f] for f in fins]
        if t == "AND" or t == "NAND":
            r = mask
            for x in a:
                r &= x
            v[g] = r if t == "AND" else ~r & mask
        elif t == "OR" or t == "NOR":
            r = 0
            for x in a:
                r |= x
            v[g] = r if t == "OR" else ~r & mask
        elif t == "XOR" or t == "XNOR":
            r = 0
            for x in a:
                r ^= x
            v[g] = r if t == "XOR" else ~r & mask
        elif t == "NOT":
            v[g] = ~a[0] & mask
        elif t in ("BUF", "BUFF"):
            v[g] = a[0]
        else:
            raise ValueError("unsupported gate " + t)
    return v


def encode(comb, pool, tag, clauses):
    """Tseitin encoding of one netlist copy; returns var lookup."""
    def var(n):
        return pool.id(tag + n)
    for g, (t, fins) in comb.items():
        y = var(g)
        xs = [var(f) for f in fins]
        if t in ("AND", "NAND", "OR", "NOR"):
            inv = t in ("NAND", "NOR")
            is_and = t in ("AND", "NAND")
            out = -y if inv else y
            if is_and:
                for x in xs:
                    clauses.append([-out, x])
                clauses.append([out] + [-x for x in xs])
            else:
                for x in xs:
                    clauses.append([out, -x])
                clauses.append([-out] + xs)
        elif t in ("XOR", "XNOR"):
            acc = xs[0]
            for i, x in enumerate(xs[1:]):
                z = pool.id("%s%s_x%d" % (tag, g, i))
                clauses += [[-z, acc, x], [-z, -acc, -x], [z, -acc, x], [z, acc, -x]]
                acc = z
            if t == "XNOR":
                clauses += [[y, acc], [-y, -acc]]
            else:
                clauses += [[-y, acc], [y, -acc]]
        elif t == "NOT":
            clauses += [[y, xs[0]], [-y, -xs[0]]]
        elif t in ("BUF", "BUFF"):
            clauses += [[-y, xs[0]], [y, -xs[0]]]
        else:
            raise ValueError("unsupported gate " + t)
    return var


def miter_equal(g_cins, g_couts, g_comb, r_comb, key_names, key_bits):
    pool, cl = IDPool(), []
    vg = encode(g_comb, pool, "g:", cl)
    vr = encode(r_comb, pool, "r:", cl)
    for i in g_cins:                       # shared inputs
        cl += [[-vg(i), vr(i)], [vg(i), -vr(i)]]
    for k, b in zip(key_names, key_bits):  # key tied to correct bitstream
        cl.append([vr(k) if b == "1" else -vr(k)])
    diffs = []
    for _name, net in g_couts:
        d = pool.id("diff:" + net)
        a, b = vg(net), vr(net)
        cl += [[-d, a, b], [-d, -a, -b], [d, -a, b], [d, a, -b]]
        diffs.append(d)
    cl.append(diffs)
    with Solver(name="cadical195", bootstrap_with=cl) as s:
        return not s.solve()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", required=True)
    ap.add_argument("--redacted", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--wrong-keys", type=int, default=100)
    ap.add_argument("--patterns", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    gi, go, gg = parse(a.golden)
    ri, ro, rg = parse(a.redacted)
    key = json.load(open(a.key))
    knames, kbits = key["key_inputs"], key["correct_key"]

    # B4: config bits are exactly the new primary inputs
    new_inputs = [x for x in ri if x not in set(gi)]
    b4 = new_inputs == knames and len(kbits) == len(knames) and go == ro

    g_cins, g_couts, g_comb = comb_view(gi, go, gg)
    r_cins, r_couts, r_comb = comb_view(ri, ro, rg)
    # B3: no combinational loop
    r_order = topo(r_cins, r_comb)
    g_order = topo(g_cins, g_comb)
    b3 = r_order is not None

    # B1: SAT miter with the correct key
    b1 = b3 and b4 and miter_equal(g_cins, g_couts, g_comb, r_comb, knames, kbits)

    # B2: wrong keys corrupt outputs
    corrupt_keys, corrupt_frac = 0, 0.0
    if b3:
        W = a.patterns
        mask = (1 << W) - 1
        base = {i: rng.getrandbits(W) for i in g_cins}
        gv = sim(g_order, g_comb, base, mask)
        for _ in range(a.wrong_keys):
            while True:
                wk = "".join(rng.choice("01") for _ in kbits)
                if wk != kbits:
                    break
            vals = dict(base)
            for k, b in zip(knames, wk):
                vals[k] = mask if b == "1" else 0
            rv = sim(r_order, r_comb, vals, mask)
            diff = 0
            for _n, net in g_couts:
                diff |= gv[net] ^ rv[net]
            if diff:
                corrupt_keys += 1
            corrupt_frac += bin(diff).count("1") / W
        corrupt_frac /= a.wrong_keys
    b2_rate = corrupt_keys / a.wrong_keys
    b2 = b2_rate >= 0.9

    ok = b1 and b2 and b3 and b4
    bench = os.path.basename(a.golden).rsplit(".", 1)[0]
    st = key.get("bitstream_stats", {})
    print("bench=%s variant=%s sites=%s key_bits=%d" % (bench, key.get("variant"), st.get("sites"), len(kbits)))
    print("B1 correct-key equivalence (SAT miter): %s" % ("PASS" if b1 else "FAIL"))
    print("B2 wrong keys corrupting outputs: %d/%d (%.0f%%), mean pattern corruption %.1f%%: %s"
          % (corrupt_keys, a.wrong_keys, 100 * b2_rate, 100 * corrupt_frac, "PASS" if b2 else "FAIL"))
    print("B3 acyclic: %s" % ("PASS" if b3 else "FAIL"))
    print("B4 config bits are new primary inputs: %s" % ("PASS" if b4 else "FAIL"))
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))

    if a.csv:
        new = not os.path.exists(a.csv)
        with open(a.csv, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["bench", "variant", "lut_size", "elements", "sites", "key_bits",
                            "traditional_8lut_bits", "bitstream_reduction_x",
                            "golden_gates", "redacted_gates", "gate_overhead_pct",
                            "B1_equiv", "B2_wrong_key_corrupt_pct", "B2_mean_pattern_corrupt_pct",
                            "B3_acyclic", "B4_key_inputs", "result"])
            w.writerow([bench, key.get("variant"), key.get("lut_size"), key.get("elements"),
                        st.get("sites"), len(kbits), st.get("stage0_traditional_8lut_bits"),
                        st.get("bitstream_reduction_x"), st.get("golden_gates"),
                        st.get("redacted_gates"), st.get("gate_overhead_pct"),
                        int(b1), round(100 * b2_rate, 1), round(100 * corrupt_frac, 1),
                        int(b3), int(b4), "PASS" if ok else "FAIL"])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
