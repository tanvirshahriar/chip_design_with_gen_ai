#!/usr/bin/env python3
"""
Custom LUT-based obfuscation (fine-grain redaction) on BENCH netlists.

Reproduces: G. Kolhe et al., "On Custom LUT-based Obfuscation", GLSVLSI 2019.

A selected gate is replaced by a small n-input LUT whose inputs are fed through
m extra 2-input elements, so the block still has n + m = 8 leaf signals
(paper Table 3). Two variants (paper Sec. 3.3):
  lutmux      : elements are 2:1 MUXes choosing real signal vs dummy wire (Fig. 2)
  lutlut      : elements are 2-input LUTs; they may absorb 2-input fan-in gates (Fig. 3b)
  traditional : baseline, one 8-input LUT per gate (no elements)

Every configuration bit (LUT contents, MUX selects, small-LUT contents) becomes a
new primary input. key.json holds the correct bitstream ("correct_key").

CLI (fixed):
  python lut_obf.py --in golden.bench --out redacted.bench --key-out key.json --seed 7
                    [--variant lutmux|lutlut|traditional] [--lut-size N]
                    [--elements M] [--num-gates G]
"""
import argparse
import json
import os
import random
from collections import deque

# Paper Table 1: number of obfuscated gates per benchmark
PAPER_GATE_COUNTS = {"c2670": 12, "c7552": 15}
DEFAULT_GATE_COUNT = 10            # assumption A9
TOTAL_INPUTS = 8                   # paper: overall input size 8 (Table 3)
DEFAULT_LUT_SIZE = {"lutmux": 4, "lutlut": 3, "traditional": 8}
LOGIC_TYPES = {"AND", "NAND", "OR", "NOR", "XOR", "XNOR", "NOT", "BUF", "BUFF"}
TWO_INPUT_TYPES = {"AND", "NAND", "OR", "NOR", "XOR", "XNOR"}


# ---------------------------------------------------------------------------
# BENCH I/O
# ---------------------------------------------------------------------------
def parse_bench(path):
    inputs, outputs, gates = [], [], {}
    with open(path) as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            up = line.upper()
            if up.startswith("INPUT"):
                inputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            elif up.startswith("OUTPUT"):
                outputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            elif "=" in line:
                lhs, rhs = line.split("=", 1)
                gtype = rhs[:rhs.index("(")].strip().upper()
                args = rhs[rhs.index("(") + 1:rhs.rindex(")")]
                gates[lhs.strip()] = (gtype, [a.strip() for a in args.split(",") if a.strip()])
    return inputs, outputs, gates


def write_bench(path, inputs, outputs, gate_lines, header):
    with open(path, "w") as f:
        for h in header:
            f.write("# " + h + "\n")
        for i in inputs:
            f.write("INPUT(%s)\n" % i)
        for o in outputs:
            f.write("OUTPUT(%s)\n" % o)
        for name, gtype, fins in gate_lines:
            f.write("%s = %s(%s)\n" % (name, gtype, ", ".join(fins)))


def gate_eval(gtype, v):
    if gtype == "AND":
        return int(all(v))
    if gtype == "NAND":
        return 1 - int(all(v))
    if gtype == "OR":
        return int(any(v))
    if gtype == "NOR":
        return 1 - int(any(v))
    if gtype == "XOR":
        return sum(v) & 1
    if gtype == "XNOR":
        return 1 - (sum(v) & 1)
    if gtype == "NOT":
        return 1 - v[0]
    if gtype in ("BUF", "BUFF"):
        return v[0]
    raise ValueError(gtype)


# ---------------------------------------------------------------------------
# Graph helpers (combinational view: a DFF ends a path)
# ---------------------------------------------------------------------------
def build_fanout(gates):
    fo = {}
    for g, (_t, fins) in gates.items():
        for f in fins:
            fo.setdefault(f, set()).add(g)
    return fo


def comb_tfo(start, fanout, gates):
    """Nets reachable from `start` through combinational gates (stop at DFFs)."""
    seen, q = {start}, deque([start])
    while q:
        n = q.popleft()
        for s in fanout.get(n, ()):
            if s in seen or gates.get(s, ("",))[0] == "DFF":
                continue
            seen.add(s)
            q.append(s)
    return seen


def comb_tfi(start, gates, inputs):
    """Gates in the combinational fan-in cone of net `start` (stop at PIs/DFFs)."""
    seen, q = set(), deque([start])
    while q:
        n = q.popleft()
        if n in seen or n in inputs or n not in gates or gates[n][0] == "DFF":
            continue
        seen.add(n)
        q.extend(gates[n][1])
    return seen


# ---------------------------------------------------------------------------
# Algorithm 1: gate selection
# ---------------------------------------------------------------------------
def select_gates(inputs, outputs, gates, n, target, rng):
    """Output cones sorted by size (largest first); add cones until the target
    count is reached; skip back-to-back gates (paper Alg. 1, C6/C7)."""
    fanout = build_fanout(gates)
    eligible = {g for g, (t, f) in gates.items()
                if t in LOGIC_TYPES and 1 <= len(f) <= n}           # A4
    # outputs of the combinational view: POs and DFF D pins (A7)
    out_points = list(dict.fromkeys(
        outputs + [gates[d][1][0] for d in gates if gates[d][0] == "DFF"]))
    cones = {o: comb_tfi(o, gates, set(inputs)) & eligible for o in out_points}
    order = sorted(out_points, key=lambda o: (-len(cones[o]), o))
    tiebreak = {g: rng.random() for g in sorted(eligible)}       # A6

    def pick(pool):
        cands = sorted(pool, key=lambda g: (len(fanout.get(g, ())), tiebreak[g]))
        chosen, res = set(), []
        for g in cands:
            parents = set(gates[g][1])
            children = fanout.get(g, set())
            if parents & chosen or children & chosen:               # no back-to-back
                continue
            chosen.add(g)
            res.append(g)
            if len(res) == target:
                break
        return res

    pool, used_cones, sel = set(), [], []
    for o in order:
        used_cones.append(o)
        pool |= cones[o]
        sel = pick(pool)
        if len(sel) >= target:
            break
    return sel, used_cones


# ---------------------------------------------------------------------------
# Custom LUT structure
# ---------------------------------------------------------------------------
def build_tree(n, m):
    """n LUT inputs; each of m 2-input elements turns one leaf into two,
    breadth-first, so there are n + m leaves (assumption A1)."""
    slots = [{"kind": "leaf"} for _ in range(n)]
    q = deque((slots, i) for i in range(n))
    for _ in range(m):
        cont, idx = q.popleft()
        node = {"kind": "elem", "ch": [{"kind": "leaf"}, {"kind": "leaf"}]}
        cont[idx] = node
        q.append((node["ch"], 0))
        q.append((node["ch"], 1))
    return slots


def leaves_of(node):
    if node["kind"] == "leaf":
        return [node]
    return leaves_of(node["ch"][0]) + leaves_of(node["ch"][1])


def elems_bfs(slots):
    out, q = [], deque(slots)
    while q:
        nd = q.popleft()
        if nd["kind"] == "elem":
            out.append(nd)
            q.extend(nd["ch"])
    return out


class Emitter:
    """Writes MUX trees as AND/OR/NOT gates (assumption A8)."""

    def __init__(self):
        self.lines = []

    def mux(self, sel, nsel, a0, a1, out):          # out = sel ? a1 : a0
        self.lines.append((out + "_t0", "AND", [nsel, a0]))
        self.lines.append((out + "_t1", "AND", [sel, a1]))
        self.lines.append((out, "OR", [out + "_t0", out + "_t1"]))

    def lut(self, ins, cfg, out):
        """LUT = MUX tree over 2^k cfg leaves; input i selects address bit i."""
        level = list(cfg)
        for i, x in enumerate(ins):
            nx = "%s_n%d" % (out, i)
            self.lines.append((nx, "NOT", [x]))
            nxt = []
            for j in range(0, len(level), 2):
                name = out if len(level) == 2 else "%s_m%d_%d" % (out, i, j // 2)
                self.mux(x, nx, level[j], level[j + 1], name)
                nxt.append(name)
            level = nxt
        return out


def redact(inputs, outputs, gates, variant, n, m, target, rng):
    sites, used_cones = select_gates(inputs, outputs, gates, n, target, rng)
    site_set = set(sites)
    fanout = build_fanout(gates)          # kept up to date as sites are wired
    live = {g: (t, list(f)) for g, (t, f) in gates.items()}
    all_nets = list(inputs) + [g for g in gates]
    key_inputs, key_bits, site_info, replaced = [], [], [], {}
    absorbed_gates = []

    for s, g in enumerate(sites):
        gtype, fins = live[g]
        slots = build_tree(n, m)
        real_slot = dict(zip(rng.sample(range(n), len(fins)), range(len(fins))))
        absorbed = []

        # --- real signals ---------------------------------------------------
        for slot, fi in real_slot.items():
            top = slots[slot]
            f = fins[fi]
            fg = live.get(f)
            can_absorb = (variant == "lutlut" and top["kind"] == "elem"
                          and all(c["kind"] == "leaf" for c in top["ch"])
                          and fg is not None and fg[0] in TWO_INPUT_TYPES
                          and len(fg[1]) == 2 and not set(fg[1]) & site_set)
            if can_absorb:                                           # A3
                top["absorb"] = f
                top["ch"][0]["net"], top["ch"][1]["net"] = fg[1]
                top["ch"][0]["real"] = top["ch"][1]["real"] = True
                absorbed.append(f)
            else:
                node = top
                while node["kind"] == "elem":                        # A2
                    p = rng.randrange(2)
                    node["pick"] = p
                    node = node["ch"][p]
                node["net"], node["real"] = f, True

        # --- dummy wires: existing nets outside the site's fan-out (C5) -------
        tfo = comb_tfo(g, fanout, live)
        real_nets = {lf["net"] for sl in slots for lf in leaves_of(sl) if "net" in lf}
        cand = [x for x in all_nets
                if x not in tfo and x not in site_set and x not in real_nets]
        rng.shuffle(cand)
        dummies = []
        for sl in slots:
            for lf in leaves_of(sl):
                if "net" not in lf:
                    lf["net"] = cand.pop() if cand else rng.choice(sorted(real_nets))
                    dummies.append(lf["net"])

        # --- configuration bits ---------------------------------------------
        pre = "cfg_s%d" % s
        lut_cfg = []
        for a in range(2 ** n):
            bits = [(a >> sl) & 1 for sl in sorted(real_slot, key=lambda k: real_slot[k])]
            lut_cfg.append(gate_eval(gtype, bits))                   # A5
        lut_names = ["%s_L%d" % (pre, a) for a in range(2 ** n)]
        elems = elems_bfs(slots)
        elem_names, elem_vals = [], []
        for j, e in enumerate(elems):
            e["id"] = j
            if variant == "lutmux":
                v = [e["pick"] if "pick" in e else rng.randrange(2)]
                nm = ["%s_E%d" % (pre, j)]
            else:
                if "absorb" in e:
                    ft = live[e["absorb"]][0]
                    v = [gate_eval(ft, [a & 1, (a >> 1) & 1]) for a in range(4)]
                elif "pick" in e:
                    v = [(a >> e["pick"]) & 1 for a in range(4)]     # pass-through
                else:
                    v = [rng.randrange(2) for _ in range(4)]
                nm = ["%s_E%d_%d" % (pre, j, a) for a in range(4)]
            e["cfg"] = nm
            elem_names += nm
            elem_vals += v

        # --- emit gates -------------------------------------------------------
        em = Emitter()

        def net_of(node):
            if node["kind"] == "leaf":
                return node["net"]
            a0, a1 = net_of(node["ch"][0]), net_of(node["ch"][1])
            out = "s%d_E%d" % (s, node["id"])
            if variant == "lutmux":
                sel = node["cfg"][0]
                nsel = out + "_ns"
                em.lines.append((nsel, "NOT", [sel]))
                em.mux(sel, nsel, a0, a1, out)
            else:
                em.lut([a0, a1], node["cfg"], out)
            return out

        lut_ins = [net_of(sl) for sl in slots]
        em.lut(lut_ins, lut_names, g)                 # site output keeps the name (S5)
        replaced[g] = em.lines

        key_inputs += lut_names + elem_names
        key_bits += lut_cfg + elem_vals

        # update graph: g now reads the leaves directly (for later TFO checks)
        for f in fins:
            fanout.get(f, set()).discard(g)
        for sl in slots:
            for lf in leaves_of(sl):
                fanout.setdefault(lf["net"], set()).add(g)
        absorbed_gates += absorbed
        site_info.append({
            "site": s, "gate": g, "type": gtype, "fanins": fins,
            "lut_size": n, "elements": len(elems),
            "leaves": sum(len(leaves_of(sl)) for sl in slots),
            "absorbed_fanin_gates": absorbed, "dummy_wires": dummies,
            "cfg_bits": len(lut_names) + len(elem_names)})

    # absorbed gates with no remaining reader are removed (Fig. 3b: replaced)
    removed = []
    po = set(outputs)
    for f in absorbed_gates:
        if f not in po and not fanout.get(f):
            removed.append(f)
    return sites, used_cones, replaced, removed, key_inputs, key_bits, site_info


def main():
    ap = argparse.ArgumentParser(description="Custom LUT-based obfuscation (Kolhe et al., GLSVLSI'19)")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key-out", required=True)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--variant", choices=["lutmux", "lutlut", "traditional"], default="lutmux")
    ap.add_argument("--lut-size", type=int, default=None)
    ap.add_argument("--elements", type=int, default=None)
    ap.add_argument("--num-gates", type=int, default=None)
    a = ap.parse_args()

    n = a.lut_size if a.lut_size is not None else DEFAULT_LUT_SIZE[a.variant]
    if a.variant == "traditional":
        m = 0 if a.elements is None else a.elements
        if m != 0:
            ap.error("traditional variant has no elements")
    else:
        m = a.elements if a.elements is not None else TOTAL_INPUTS - n
    bench = os.path.basename(a.inp).rsplit(".", 1)[0]
    target = a.num_gates if a.num_gates is not None else PAPER_GATE_COUNTS.get(bench, DEFAULT_GATE_COUNT)
    rng = random.Random(a.seed)

    inputs, outputs, gates = parse_bench(a.inp)
    sites, cones, replaced, removed, key_inputs, key_bits, info = redact(
        inputs, outputs, gates, a.variant, n, m, target, rng)

    lines = []
    removed_set = set(removed)
    for g, (t, f) in gates.items():
        if g in replaced:
            lines += replaced[g]
        elif g not in removed_set:
            lines.append((g, t, f))
    header = ["Custom LUT obfuscation (Kolhe et al., GLSVLSI 2019): variant=%s n=%d m=%d sites=%d"
              % (a.variant, n, m, len(sites)),
              "configuration bits are primary inputs cfg_*; correct bitstream in key file"]
    write_bench(a.out, inputs + key_inputs, outputs, lines, header)

    golden_gates = len(gates)
    stage0 = len(sites) * 2 ** TOTAL_INPUTS           # one 8-input LUT per site
    stage1 = len(key_bits)
    stats = {
        "golden_gates": golden_gates,
        "redacted_gates": len(lines),
        "gate_overhead_pct": round(100.0 * (len(lines) - golden_gates) / golden_gates, 2),
        "sites": len(sites),
        "stage0_traditional_8lut_bits": stage0,
        "stage1_this_variant_bits": stage1,
        "lut_bits": len(sites) * 2 ** n,
        "element_bits": stage1 - len(sites) * 2 ** n,
        "bitstream_reduction_x": round(stage0 / stage1, 2) if stage1 else None,
    }
    key = {
        "scheme": "custom LUT obfuscation (Kolhe et al., GLSVLSI 2019)",
        "variant": a.variant, "lut_size": n, "elements": m, "leaves_per_site": n + m,
        "seed": a.seed, "target_gates": target, "cones_used": cones,
        "key_inputs": key_inputs,
        "correct_key": "".join(str(b) for b in key_bits),
        "removed_absorbed_gates": removed,
        "bitstream_stats": stats,
        "sites": info,
    }
    with open(a.key_out, "w") as f:
        json.dump(key, f, indent=1)

    print("bench=%s variant=%s n=%d m=%d sites=%d/%d key_bits=%d gates %d->%d (%+.1f%%) "
          "bitstream 8-LUT=%d -> this=%d"
          % (bench, a.variant, n, m, len(sites), target, stage1, golden_gates, len(lines),
             stats["gate_overhead_pct"], stage0, stage1))


if __name__ == "__main__":
    main()
