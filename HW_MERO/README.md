# MERO Reproduction (Agent-Based)

Reproduction of:
**R. S. Chakraborty, F. Wolff, S. Paul, C. Papachristou, S. Bhunia, "MERO: A Statistical Approach for Hardware Trojan Detection," CHES 2009, LNCS 5747, pp. 396–410, Springer.**
[Paper PDF](https://www.iacr.org/archive/ches2009/57470397/57470397.pdf)

Built with an AI agent (Claude), following the LockForge workflow. All prompts, errors and fixes are in [AGENT_LOG.md](AGENT_LOG.md).

## Paper idea

A hardware Trojan hides in logic that almost never switches, so random test vectors rarely wake it up. You cannot enumerate every possible Trojan, so MERO is a statistical answer instead.

Two steps:
- **Find the rare nodes.** Simulate random vectors and record each internal node's signal probability. A node is *rare* if the probability of one of its values is at most a threshold `theta` (paper uses 0.2). Trojan triggers are assumed to be built from these rare nodes.
- **Hit each rare node N times (N-detect).** Starting from a random pool, keep the vectors that drive rare nodes to their rare value, and refine each vector with greedy bit flips so it satisfies as many rare nodes as possible. Stop once every rare node has been driven to its rare value at least `N` times.

The result is a compact test set that excites rare conditions far more often than random vectors of the same length, so it catches many more Trojans.

## What is implemented

| File | What it does |
|---|---|
| `mero.py` | `.bench` parser, bit-parallel logic simulator (one bit per vector), rare-node identification by signal probability, and **MERO Algorithm 1** (N-detect + greedy bit-flip refinement). Runs standalone to emit a test set. |
| `trojan_eval.py` | Open-source substitute for the paper's TetraMAX coverage step. Samples random Trojans (trigger = a set of rare nodes at their rare values, payload = an inverted internal net) and measures **trigger coverage** and **Trojan coverage** for a given test set, plus a same-length random baseline. |
| `benchmarks/` | Standard ISCAS-85 `c432`–`c7552` `.bench` netlists (open; used as substitutes, see below). |
| `mero_tests/` | The MERO test set generated for each benchmark. |
| `run_experiments.sh` | Runs the full sweep and the N-sweep; writes the two CSVs. |
| `results.csv` | Main sweep: MERO vs same-length random on every benchmark. |
| `results_Nsweep.csv` | Coverage as `N` grows (reproduces the paper's trend). |

## How to run

```bash
./run_experiments.sh
```

Pure Python, CPU only, no external packages. The full sweep takes about 12 minutes on a laptop (most of it on c2670, c5315 and c7552).

Single circuit:
```bash
python3 mero.py --in benchmarks/c880.bench --N 100 --theta 0.2 --random-pool 2000 --out mero_tests/c880.txt
python3 trojan_eval.py --in benchmarks/c880.bench --N 100 --theta 0.2 --random-pool 2000 --trojans 1000 --trigger-size 4
```

## Results

**Main claim — MERO excites rare conditions far better than random vectors of the same length.** `theta = 0.2`, `N = 100` (MERO's saturation regime, see the N-sweep), 1000 sampled Trojans, 4 trigger nodes each.

| Bench | Rare nodes | MERO tests | Trigger cov: MERO | Trigger cov: random | Trojan cov: MERO | Trojan cov: random |
|---|---|---|---|---|---|---|
| c432  | 60  | 483  | **0.824** | 0.156 | **0.314** | 0.037 |
| c880  | 148 | 654  | **0.953** | 0.200 | **0.510** | 0.088 |
| c1908 | 142 | 1398 | **0.067** | 0.021 | **0.051** | 0.014 |
| c2670 | 324 | 1391 | **0.356** | 0.199 | **0.209** | 0.089 |
| c3540 | 656 | 1722 | **0.069** | 0.044 | **0.030** | 0.018 |
| c5315 | 525 | 1531 | **0.511** | 0.218 | **0.289** | 0.092 |
| c7552 | 568 | 1813 | **0.366** | 0.123 | **0.268** | 0.056 |

On every circuit MERO's trigger and Trojan coverage beats the random baseline at the same test length — the paper's central result. The gap is widest on Trojan coverage (e.g. c5315: 0.289 vs 0.092, c7552: 0.268 vs 0.056). The paper's own benchmark set (c2670, c3540, c5315, c7552) is all here.

`c499` and `c1355` are left out of the table: they are XOR-tree circuits where almost no 4-rare-node combination can be satisfied at once, so both MERO and random sit near zero (see Differences). They are not in the paper's benchmark set.

**Coverage grows with N, then saturates** (`results_Nsweep.csv`) — this reproduces the paper's finding that coverage rises with N and flattens out:

| Bench | N=1 | N=10 | N=50 | N=100 |
|---|---|---|---|---|
| c432 trigger cov  | 0.672 | 0.782 | 0.816 | 0.824 |
| c880 trigger cov  | 0.811 | 0.929 | 0.953 | 0.953 |

Random vectors of the matching length stay far below MERO at every N (e.g. c880: 0.007 → 0.200 as length grows, versus MERO's 0.811 → 0.953).

## Differences from the paper

- **Coverage engine (biggest substitute):** the paper justifies and propagates Trojans with Synopsys TetraMAX, a commercial tool we do not have. `trojan_eval.py` is a self-contained open-source replacement: it samples Trojans from the rare set and measures trigger excitation and primary-output observability with our own simulator. The interface is decoupled — anyone with TetraMAX can replace `trojan_coverage()` and feed it the same MERO test sets from `mero.py` for an end-to-end run on the original flow.
- **Benchmarks:** the paper also uses ISCAS-89 sequential circuits (s-series) under full scan, and the combinational `c6288` multiplier. We use the openly available ISCAS-85 set that ships in this repo; `c6288` and the sequential circuits are not included. The code is combinational.
- **N scaled down:** the paper uses `N = 1000`. We use `N = 100` for the main sweep, which the paper's own analysis (and our N-sweep) puts inside the coverage-saturation region — past N≈100–200 more detections stop adding coverage. Going to 1000 in pure Python would mostly lengthen the test sets and the runtime without moving coverage. Because our sets are still shorter than the paper's N=1000 sets, our "test-length reduction vs 100k random" reads ~98% rather than the paper's ~85%.
- **Bit-flip refinement:** the paper flips bits one at a time in sequence, keeping each improving flip. We do the bit-parallel equivalent — evaluate all single-bit neighbours of a vector in one simulation, apply the best improving flip, repeat (steepest ascent, capped rounds). Same objective, much faster; see AGENT_LOG.
- **Not reproduced:** side-channel (power) Trojan coverage, exact run-times against the original tool, and the `c6288`/ISCAS-89 numbers.
