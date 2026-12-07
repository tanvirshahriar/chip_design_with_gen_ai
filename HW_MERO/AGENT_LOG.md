# Agent Interaction Log

Agent: Claude (Anthropic), running as an agent with a shell, file tools and web search.
User: Tanvir Shahriar.
This log records the prompts I gave, what the agent did, the errors it hit, and how it fixed them.

---

## Session 1 — Picking the paper (Dec 4)

**Prompt:**
> [assignment text + sheet] which one to do ... consider all on the HT tab pick the easiest fastest one

**Agent actions:**
- Read the HT sheet. Listed insertion, detection and the papers already claimed.
- Compared all HT papers for reproduction effort on a CPU with open data.
- Picked **MERO (Detection #1, Chakraborty et al., CHES 2009)**.

**Reasoning given:**
- No ML and no training: it is a statistical test-generation algorithm, pure Python.
- Runs on open ISCAS benchmarks, so no proprietary PDK or dataset is needed.
- Simple, well-known algorithm with a clear pass/fail signal (MERO should beat random at the same test length).

---

## Session 2 — Format and plan (Dec 4)

**Prompt:**
> get that started. we did the LL one earlier if u want format tips [GateLock repo] here is the prompt for the PREVIOUS assignment [assignment text]

**Agent actions:**
- Cloned the GateLock repo and read its layout: one `<Name>.py` with argparse, a second script, `benchmarks/`, a locked/output folder, `results.csv`, `run_experiments.sh`, `README.md`, `AGENT_LOG.md`.
- Fetched the MERO paper (IACR archive PDF) for Algorithm 1, the rare-node definition and `theta`, the N-detect idea, the bit-flip refinement, the benchmarks and the metrics.
- Decided the repo layout: `mero.py` (generator), `trojan_eval.py` (coverage), reuse the ISCAS-85 benchmarks, two CSVs, run script, README, this log.

---

## Session 3 — Implementation (Dec 4)

### Step 1: Parser

- **Issue:** first guess at the `.bench` gate format was wrong. These files write gates as `out = type(in1, in2)` with lowercase type names (`and`, `nand`, `nor`, `not`, `buf`, `or`, `xor`), not `OUT = AND(...)`.
- **Fix:** parser splits on `=`, lowercases the type, strips comments. Confirmed the gate types present across all nine benchmarks before trusting it.

### Step 2: Simulator

- Chose a bit-parallel simulator: each node holds a Python big-int, one bit per vector. Signal probability is then one `int.bit_count()` per node over all random vectors at once. This keeps rare-node estimation fast without NumPy.

### Step 3: MERO Algorithm 1

- Implemented rare-node ID (`theta = 0.2`), the random pool, scoring by satisfied-rare count, N-detect bookkeeping, and greedy bit-flip refinement.
- First version refined by flipping each input bit one at a time and re-simulating the whole circuit for every flip.

### Step 4: Runtime error

- **Issue:** on `c7552` (207 inputs, 3512 gates) the per-bit full re-simulation did not finish in 2 minutes. c2670 and c5315 took 35–60 s each.
- **Fix:** rewrote refinement as bit-parallel steepest ascent — build one width-(n+1) simulation whose columns are the vector and all its single-bit flips, apply the best improving flip, repeat for a capped number of rounds. c7552 dropped to ~32 s and the c432 result was unchanged (trigger cov 0.797 before and after). Logged as a deviation in the README.

### Step 5: Coverage substitute

- The paper uses TetraMAX for Trojan justification/propagation. We do not have it.
- Built `trojan_eval.py`: sample Trojans (trigger = subset of rare nodes at rare values, payload = an inverted internal net), then measure trigger excitation and primary-output observability with our own simulator. Kept the coverage function decoupled so a TetraMAX user can swap it in.

---

## Session 4 — Experiments (Dec 4)

**Agent actions:**
- Ran the full sweep (9 benchmarks) plus an N-sweep on c432 and c880.
- **Finding:** MERO beats same-length random by several times on 7 of 9 circuits. The N-sweep reproduces the paper's trend — coverage rises with N and saturates (c880: 0.81 → 0.95).
- **Issue / honest note:** `c499` and `c1355` give near-zero trigger coverage for both MERO and random. These are XOR-tree circuits where almost no 4-rare-node combination is jointly satisfiable. They are not in the paper's benchmark set, so I kept them out of the headline table and flagged them in the README rather than hiding them.
- **Scaling note:** first ran the sweep at `N = 10` so it finished in ~7 min.

---

## Session 5 — Rerun at N=100 (Dec 4)

**Prompt:**
> why do 10 instead of 1000 ... lets do 100

**Agent actions:**
- Explained the choice: runtime in pure Python, plus the paper's own finding that coverage saturates around N≈200, so N=1000 mostly adds vectors, not coverage.
- Reran the full main sweep at `N = 100`, pool 2000 (matching the N-sweep settings). Took ~12 min; c2670/c5315/c7552 dominate.
- Result holds: MERO beats same-length random on all 7 non-XOR circuits, widest on Trojan coverage (c5315: 0.289 vs 0.092). At the higher N the random baseline rises too, so the ratio narrows versus N=10, but MERO stays clearly ahead. Updated `results.csv`, the README table and the run script to N=100. Kept the N=10 numbers in `results_N10_backup.csv` for reference.
