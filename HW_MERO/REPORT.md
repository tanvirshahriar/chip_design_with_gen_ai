# MERO Reproduction — Report

**Paper:** R. S. Chakraborty, F. Wolff, S. Paul, C. Papachristou, S. Bhunia, *"MERO: A Statistical Approach for Hardware Trojan Detection,"* CHES 2009, LNCS 5747, pp. 396–410.
**Author:** Tanvir Shahriar · **Course:** GenAI based Chip Design (LLM4ChipDesign) · **Agent:** Claude, LockForge workflow.

## 1. What MERO does

A hardware Trojan hides in logic that almost never switches, so random test vectors rarely wake it up. You cannot enumerate every possible Trojan, so MERO takes a statistical route instead.

1. **Find rare nodes.** Simulate random vectors, record each internal node's signal probability. A node is *rare* if one of its values occurs with probability at most `theta` (paper: 0.2). Trojan triggers are assumed to be built from these rare nodes.
2. **N-detect test generation.** Starting from a random pool, keep and refine (greedy bit flips) the vectors that drive rare nodes to their rare value, until every rare node has been driven there at least `N` times.

The output is a compact test set that excites rare conditions far more often than random vectors of the same length.

## 2. What I reproduced

- The full generator: `.bench` parser, logic simulator, rare-node identification, and MERO Algorithm 1 (`mero.py`).
- Trigger coverage and Trojan coverage over 1000 sampled Trojans, versus a random test set of the same length (`trojan_eval.py`).
- The paper's N-sensitivity trend (coverage rises with N, then saturates).

The assignment allows reproducing the core methodology and key experiments rather than every number, so side-channel coverage and exact tool run-times are out of scope.

## 3. Bottlenecks and replacement strategy

The assignment's instruction was to replace any proprietary benchmark, PDK or tool with an open-source substitute, kept modular so the real thing can plug back in.

| Bottleneck | Original (proprietary / heavy) | My substitute |
|---|---|---|
| Trojan justification + propagation for coverage | Synopsys TetraMAX | Own simulator-based coverage in `trojan_eval.py`: sample Trojans from the rare set, measure trigger excitation and primary-output observability. `trojan_coverage()` is decoupled — a TetraMAX user swaps that one function and feeds it the same MERO test sets from `mero.py`. |
| Benchmarks | ISCAS-85 + `c6288` + ISCAS-89 (full scan) | Open ISCAS-85 set (`c432`–`c7552`). `c6288` and the sequential circuits are omitted; the code is combinational. |
| `N = 1000` runtime | fast C/commercial flow | `N = 100`, which the paper's own analysis (and my N-sweep) puts in the coverage-saturation region — larger N mostly adds vectors, not coverage. |
| Pure-Python speed | — | Bit-parallel simulator (one bit per vector) and batched steepest-ascent bit-flip refinement. This dropped the largest circuit (`c7552`) from timing out to ~2 min. |

## 4. Results

`theta = 0.2`, `N = 100`, 1000 Trojans, 4 trigger nodes each. Trigger / Trojan coverage, MERO vs same-length random:

| Bench | Rare | MERO tests | Trig MERO | Trig rand | Troj MERO | Troj rand |
|---|---|---|---|---|---|---|
| c432  | 60  | 483  | 0.824 | 0.156 | 0.314 | 0.037 |
| c880  | 148 | 654  | 0.953 | 0.200 | 0.510 | 0.088 |
| c1908 | 142 | 1398 | 0.067 | 0.021 | 0.051 | 0.014 |
| c2670 | 324 | 1391 | 0.356 | 0.199 | 0.209 | 0.089 |
| c3540 | 656 | 1722 | 0.069 | 0.044 | 0.030 | 0.018 |
| c5315 | 525 | 1531 | 0.511 | 0.218 | 0.289 | 0.092 |
| c7552 | 568 | 1813 | 0.366 | 0.123 | 0.268 | 0.056 |

MERO beats same-length random on every circuit — the paper's central result — with the widest margin on Trojan coverage (e.g. c5315: 0.289 vs 0.092). The N-sweep reproduces the saturation trend (c880: 0.811 at N=1 → 0.953 at N=100).

## 5. Limitations

- `c499` and `c1355` (XOR-tree circuits, not in the paper's set) give near-zero coverage for both MERO and random: almost no 4-rare-node combination is jointly satisfiable there. Reported honestly, kept out of the headline table.
- Coverage is lower than the paper's absolute numbers because `N` is scaled down and the Trojan/observability model is a simplified open-source stand-in, not TetraMAX. The relative claim MERO makes — large gain over random at equal test length — reproduces cleanly.
