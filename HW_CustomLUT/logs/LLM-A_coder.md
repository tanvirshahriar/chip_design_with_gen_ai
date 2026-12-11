# LLM-A · Coder log (has the paper)

Model: Claude (Opus), this session. It reads the paper; it never sees the judge's chat.
Paper: G. Kolhe et al., "On Custom LUT-based Obfuscation," GLSVLSI 2019 (author copy, GMU).
Every prompt below is the exact text sent. Replies are kept short; long outputs are saved as files and linked.

---

## Step 0 · System prompt

> You are LLM-A in the LockForge paper-to-code framework: a hardware-security researcher and Python engineer. You have the paper "On Custom LUT-based Obfuscation" (Kolhe et al., GLSVLSI 2019). Turn it into a faithful, runnable implementation that works on gate-level BENCH netlists. Implement the paper's own mechanisms (custom LUT + MUX / LUT + LUT), not a generic substitute like XOR key gates. Use the paper's parameters and terms. Where the paper is silent, say so and state the assumption you make.

---

## Step 1 · Forethought

### Prompt 1 · overview

> Read the paper and explain its redaction scheme briefly. Cover: threat model, what is inserted or removed, how the configuration restores function, and the algorithm steps in order.

**Reply:**

- **Threat model.** Oracle-guided SAT attack by an untrusted foundry or end user. They hold the obfuscated netlist and a working chip. Scan chains are readable. The LUT configuration lives in tamper-proof memory (MTJ cells).
- **Problem.** Plain LUT obfuscation needs big LUTs (about 8 inputs) to survive SAT. That costs a lot of area and power.
- **What is inserted.** A selected gate is replaced by a *custom LUT*: a small n-input LUT whose inputs are fed through extra 2-input elements, so the whole block still looks like an 8-input function.
  - **LUT+MUX:** each LUT input comes from a 2:1 MUX that picks between the real signal and a dummy wire. MUX size is capped at 2.
  - **LUT+LUT:** the 2:1 MUXes become 2-input LUTs. These can act as a MUX or as any 2-input function, so the gates feeding the LUT get absorbed too.
- **What restores function.** The LUT contents plus the MUX selects / small-LUT contents. That is the bitstream. Only the IP owner knows it.
- **Algorithm (Alg. 1).** Strip sequential elements → build the graph → list output fan-in cones → sort cones by gate count, largest first → take the fewest cones that reach the target gate count → replace gates with custom LUTs, skipping a gate whose parent is already a LUT → SAT-attack and synthesize → if not resilient, raise the gate count.
- **Chosen configs.** 4+4 for LUT+MUX and 3+5 for LUT+LUT. Both timed out the SAT attack on C7552. Baseline is one 8-input LUT per gate.

### Prompt 2 · concepts

> List the crucial concepts of the scheme, 5 to 10 of them, precise enough to guide coding and to check in code. Also list the parameters (paper values where given), the benchmarks, and every ambiguity with the assumption you will make. Return JSON: concepts, parameters, benchmarks_in_paper, ambiguities.

**Reply:** saved in full as [concepts.json](concepts.json). Short version:

| ID | Concept | Paper |
|---|---|---|
| C1 | Selected gate → n-input LUT; its 2^n bits are secret configuration | Sec. 3.1 |
| C2 | LUT+MUX: each LUT input behind a 2:1 MUX (real vs dummy); selects are key bits | Sec. 3.3, Fig. 2 |
| C3 | LUT+LUT: MUXes become 2-input LUTs that may implement fan-in gates | Sec. 3.3, Fig. 3b |
| C4 | n + m matches the overall input size of 8 (splits 7+1 … 2+6; picked 4+4 and 3+5) | Table 3 |
| C5 | Dummy wires come from anywhere in the circuit, but must not create cycles | Sec. 3.3 |
| C6 | Alg. 1 selection: output cones, sorted largest first, fewest cones to reach the count | Sec. 3.2, Alg. 1 |
| C7 | No back-to-back: skip a gate whose parent is already a LUT | Alg. 1, Sec. 3.3 |
| C8 | Gate counts: C2670 = 12, C7552 = 15 | Table 1 |
| C9 | Lower overhead than one 8-input LUT per gate (smaller bitstream, fewer cells) | Sec. 4, Table 4 |

**Ambiguities and the assumption I make:**

| # | Paper is silent on | Assumption |
|---|---|---|
| A1 | Meaning of n and m in Table 3 | n = LUT size, m = number of 2-input elements. Each element turns one leaf into two, so leaves = n + m = 8. If m > n, elements stack into a second level (needed for 3+5). |
| A2 | Which of the 8 leaves are real | The gate's real fan-ins go to distinct LUT inputs, each down one leaf path. All other leaves are dummy wires. |
| A3 | What the 2-input LUTs compute | If a real fan-in is a 2-input gate, the 2-input LUT absorbs it (its truth table, fed by that gate's inputs). Otherwise it is set as a pass-through. |
| A4 | Which gates are eligible | Combinational gates with fan-in ≤ n, so the main LUT can hold the function. |
| A5 | Main LUT contents on dummy inputs | Don't-care. The gate's function is copied across them. |
| A6 | "Prefer low output corruptibility" — no formula | Inside the chosen cones, try gates with smaller fan-out first; seeded shuffle for ties. |
| A7 | Sequential designs | Keep flip-flops as-is. Q pins act as inputs and D pins as outputs (full-scan view, matching the readable-scan threat model). |
| A8 | Cell-level LUT (MTJ) | Modeled as a MUX tree with `cfg_*` leaves. Each MUX is written as AND/OR/NOT so the logic-locking checker reads it unchanged. |
| A9 | Gate count for other benchmarks | 10 by default, capped by the eligible gates. |
| A10 | PPA numbers (MTJ synthesis) | Not available. Overhead reported as bitstream bits and gate count. |

**Bottleneck noted:** this workspace could not download the PDF (host blocked). I read the author's copy through a web-fetch extraction. The paper's Alg. 1 pseudocode came through garbled, so the steps above follow the paper's prose.

**Check of the concepts against the paper:** C1–C9 re-read against the paper text. C4 needed a second look: Table 3 does not define n and m, so it is logged as ambiguity A1, not as a paper fact.

---

## Step 2 · BCSRP checklist

### Prompt 3 · checklist

> Generate the YAML BCSRP checklist for this scheme, in the LockForge repo format. Score = max{1, 10(0.4B + 0.3C + 0.2S + 0.1R) − P}. Rules: C items must cover every concept C1–C9. Include B1 (correct bitstream ≡ golden) and B2 (wrong bitstreams corrupt outputs), which I check by running the code, plus scheme-specific checks. Every S item needs a concrete, code-checkable check. P penalties: severity 3 for omissions that make it not this paper's scheme, 2 for broken wiring of a core mechanism, 1 for parameter mismatches. Items are TRUE/FALSE and cite the paper.

**Reply:** saved as [CustomLUT_BCSRP.yaml](../CustomLUT_BCSRP.yaml).
4 B checks, 9 C items, 7 S items, 8 P penalties.
Key ones: B1 SAT-miter equivalence, B3 no loops, S1 LUT = MUX tree with `cfg_*` leaves, S4 n + m leaves per site, P1 (3) XOR key gates instead of LUTs, P2 (3) no MUX/2-input-LUT elements.
From here the checklist may only grow.

---

## Step 3 · Implement

### Prompt 4 · first implementation

> Make one Python implementation of this scheme and validate it on the small circuit below. Follow the paper's mechanisms exactly.
> CLI: `python lut_obf.py --in <golden.bench> --out <redacted.bench> --key-out <key.json> --seed <int> [--variant lutmux|lutlut|traditional] [--lut-size N] [--elements M] [--num-gates G]`
> - Every configuration bit (LUT contents, MUX selects, small-LUT contents) must be a NEW primary input. key.json must hold `correct_key` and `bitstream_stats`.
> - Build each LUT as a MUX tree over 2^n `cfg_*` bits. Write MUXes as AND/OR/NOT.
> - Defaults: LUT+MUX 4+4, LUT+LUT 3+5, traditional 8. Gate counts from Table 1.
> - Report bitstream size against the one-8-input-LUT-per-gate baseline.
> Small validation circuit: `s27.bench` (4 inputs, 3 flip-flops, 10 gates).

**Reply:** [lut_obf.py](../lut_obf.py) (single file, fixed CLI). Also a checker [tests/check.py](../tests/check.py) that does not import the implementation: B1 SAT miter, B2 wrong keys, B3 loops, B4 key inputs.
Structure in short: Alg. 1 selection → per site, a tree of n LUT inputs + m two-input elements (8 leaves) → real fan-ins down one path each, dummy wires outside the site's fan-out → LUT and element bits written as `cfg_s<site>_L<addr>` / `cfg_s<site>_E<j>`.

---

## Step 4 · Refine

### Round 1 · local run on s27

> Local execution of your code produced this report:
> ```
> s27 lutmux      sites=5/10 key_bits=100  B1 PASS  B2 100/100  B3 PASS  B4 PASS  RESULT: PASS
> s27 lutlut      sites=5/10 key_bits=140  B1 PASS  B2 100/100  B3 PASS  B4 PASS  RESULT: PASS
> s27 traditional sites=5/10 key_bits=1280 B1 PASS  B2 100/100  B3 PASS  B4 PASS  RESULT: PASS
> negative control (site 0 LUT bits inverted in correct_key): B1 FAIL, RESULT: FAIL
> ```
> Diagnose anything wrong and patch, keeping the paper's mechanisms. CLI unchanged.

**Reply:** All checks pass, and the checker correctly fails a wrong key. Only 5 of the 10 target sites fit in s27: it has 10 gates, and the no-back-to-back rule (C7) blocks the rest. That is expected, not a bug. No patch. Move on to the ISCAS-85 set.

### Round 2 · local run on the ISCAS-85 set

> Local execution report (`./run_experiments.sh`, 10 benchmarks x 3 variants, 16 s):
> ```
> 30/30 RESULT: PASS (B1 SAT-miter equivalence, B2 100/100 wrong keys corrupt, B3 acyclic, B4 key inputs)
> c2670 sites 12, c7552 sites 15, others 10
> key bits per site: traditional 256, lutmux 20, lutlut 28
> c7552 gates: golden 3512 -> traditional 15092, lutmux 4472, lutlut 4682
> lutlut: 2-10 fan-in gates absorbed per circuit
> ```
> Diagnose anything wrong and patch. CLI unchanged.

**Reply:** Nothing failing. The numbers line up with the paper's claim: same 8-leaf input size, 12.8x (4+4) and 9.1x (3+5) smaller bitstream than one 8-input LUT per gate, and about 12x fewer added gates on c7552. Gate counts match Table 1 (C2670 = 12, C7552 = 15). No patch. Ready for the judge.

---

## Step 5 · Judge preparation

### Prompt 7 · T/F questions

> Write 10 conceptual true/false statements about the implementation. Ground each in the paper (cite where). Roughly half must be FALSE. Give the answer key separately; the judge only gets the statements.

**Reply:**

| # | Statement | Key | Paper |
|---|---|---|---|
| 1 | Each LUT+MUX element is a 2:1 MUX choosing between a real signal and a dummy wire, with one key bit as its select. | T | Sec. 3.3, Fig. 2 |
| 2 | In the LUT+MUX variant, the MUXes can be wider than 2:1 (for example 4:1 primitives) to cut the number of select bits. | F | Sec. 3.3 (MUX size capped at 2) |
| 3 | The default LUT+LUT configuration uses one 3-input LUT together with five 2-input LUTs. | T | Table 3, Fig. 3b |
| 4 | In the default configurations, LUT size plus the number of 2-input elements adds up to 16. | F | Table 3 (adds up to 8) |
| 5 | Dummy wires may be any net, including nets in the transitive fan-out of the replaced gate. | F | Sec. 3.3 (no cycles) |
| 6 | Two directly connected gates can both be replaced, so one custom LUT may feed another. | F | Alg. 1, Sec. 3.3 (no back-to-back) |
| 7 | Gate selection starts from the primary-output fan-in cones, taking the largest cones first. | T | Sec. 3.2, Alg. 1 |
| 8 | In LUT+LUT, the 2-input LUTs can implement functions other than a MUX, such as the function of a fan-in gate. | T | Sec. 3.3 |
| 9 | The traditional baseline replaces each selected gate with an 8-input LUT holding 256 configuration bits. | T | Sec. 4 (2^8 bits) |
| 10 | The configuration bits are hard-wired as constants inside the obfuscated netlist. | F | Sec. 3.1, 4.3 (secret, stored in MTJs) |

5 TRUE, 5 FALSE.

---

## Step 5 · Validation result (LLM-A checks the judge)

**Judge explanation vs my overview.** It matches on every point: gate → LUT as a MUX tree, 2-input elements giving 8 leaves, MUX vs 2-input-LUT variants, fan-in absorption, dummies outside the fan-out, cone-based selection with no back-to-back, config bits as new inputs. It recovered the scheme without seeing the paper.

**Score.** 9.7 / 10 (B 1.0, C 0.889, S 1.0, R 1.0, P 0). The only FALSE item is C9: the code reports bitstream size against the 8-input-LUT baseline, but compares gate count only with the golden netlist. The gate-count comparison against the traditional variant comes from running both variants (results.csv), not from inside one run. Left as is and noted in the report.

**T/F.** Judge vs key: 9 / 10.

| # | Key | Judge | |
|---|---|---|---|
| 1 | T | T | ✓ |
| 2 | F | F | ✓ |
| 3 | T | F | ✗ |
| 4 | F | F | ✓ |
| 5 | F | F | ✓ |
| 6 | F | F | ✓ |
| 7 | T | T | ✓ |
| 8 | T | T | ✓ |
| 9 | T | T | ✓ |
| 10 | F | F | ✓ |

The miss on #3 is my wording, not the code. "Together with" reads as "beside". The judge correctly says the five 2-input LUTs feed the 3-input LUT, which is what the code builds and what Fig. 3b shows.

**Acceptance: Score 9.7 ≥ 8, T/F 9/10 ≥ 8, 30/30 local runs pass → ACCEPTED.** No more rounds.

Two edge cases the judge raised, kept for the report: when the dummy pool is empty, a real net is reused as a dummy (never hit in our runs); with non-default n/m splits, not every LUT input gets an element.
