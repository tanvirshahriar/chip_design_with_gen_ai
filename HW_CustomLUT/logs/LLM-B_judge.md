# LLM-B · Judge log (code only, no paper)

Model: Claude Sonnet, run as a fresh agent: a different model and a separate context from LLM-A.
It was only allowed to read a code-only pack: `lut_obf.py`, `tests/check.py`, `CustomLUT_BCSRP.yaml`, and a local execution report. It never saw the paper or the LLM-A log.
Prompts were sent one per turn, in the same judge chat.

---

## System prompt

> You are LLM-B, an independent reviewer in the LockForge framework (LLM-as-Judge and LLM-as-Examiner). You have NOT seen the paper the code is based on, and you must not look for it. Reason ONLY from the code and execution report you are shown. Be strict and literal: credit a mechanism only if you can point to the code that realizes it.
> Access rule: read files only inside the judge pack. Do not search the web or run the code.

---

## Prompt 8 · explain

> Explain the hardware IP redaction scheme implemented in this code: what is inserted or removed, how the key/configuration works, the algorithm step by step, and the security rationale it seems to target.

**Reply:**

**Inserted / removed**
- Each selected gate is deleted and rebuilt (`redact`) as a LUT made from a MUX tree (`Emitter.lut`, `Emitter.mux`), written as AND/OR/NOT gates.
- The LUT inputs pass through m extra 2-input elements (`build_tree`), so each site has n + m = 8 leaf signals.
  - `lutmux`: each element is a 2:1 MUX with one select bit.
  - `lutlut`: each element is a 2-input LUT with 4 bits.
  - `traditional`: one 8-input LUT, no elements.
- Leaves that do not carry a real fan-in get dummy wires: existing nets outside the site's combinational fan-out, so no loop is created.
- In `lutlut`, a 2-input fan-in gate can be absorbed into an element, and is removed if nothing else reads it.

**Key / configuration**
- Every config bit is a new primary input `cfg_s*`: LUT contents (`_L`) and element bits (`_E`).
- `key.json` stores `correct_key` in `key_inputs` order.
- LUT bits come from `gate_eval` over the real-signal slots. Element bits route or pass through the real signal, and are random where they only feed dummies.

**Algorithm**
1. `parse_bench` reads the netlist.
2. `select_gates`: eligible = logic gates with 1..n fan-ins; output cones sorted largest first and added until the target is met; low fan-out first with a seeded tiebreak; back-to-back gates skipped.
3. Per site: `build_tree`; real fan-ins put in random LUT slots, with a random descent (`pick`) through elements; dummies filled in; config bits computed; gates emitted, keeping the original output net name.
4. `main` writes the redacted bench, the key, and bitstream stats that compare 8-input-LUT bits with this variant's bits.

**Security rationale**
- Without the bitstream an attacker cannot tell the gate function, or which inputs are real and which are dummy.
- The 8-leaf blocks hide the true fan-in count. Dummies and absorbed gates add structural ambiguity.
- The structure cuts bitstream size and overhead compared with one 8-input LUT per gate (`bitstream_reduction_x`).
- `tests/check.py` verifies it: B1 SAT-miter equivalence, B2 wrong-key corruption, B3 no loops, B4 key bits are the new inputs.

---

## Prompt 9 · score

> Use the BCSRP checklist in CustomLUT_BCSRP.yaml to evaluate this implementation and score it (1-10). Score = max{1, 10(0.4B + 0.3C + 0.2S + 0.1R) − P}. Mark every B, C, S item TRUE/FALSE with code evidence, compute the fractions, list triggered penalties, give the final score. Be strict.

**Reply:**

| Item | Verdict | Evidence |
|---|---|---|
| B1–B4 | TRUE | 30/30 PASS in execution report; negative control fails as it should; `main` writes `correct_key` / `key_inputs` |
| C1 | TRUE | `Emitter.lut` MUX tree over 2^n `cfg_*` leaves, filled from `gate_eval` |
| C2 | TRUE | `lutmux` element = MUX with key-bit select; at 4+4 every LUT input gets one, sibling leaf is a dummy |
| C3 | TRUE | `lutlut` element = 4-bit `em.lut`; `absorb` sets the fan-in gate's truth table |
| C4 | TRUE | `TOTAL_INPUTS = 8`, `m = 8 − n`, defaults 4 / 3 / 8 |
| C5 | TRUE | dummies from nets outside `comb_tfo`; edge case: empty pool falls back to a real net |
| C6 | TRUE | `select_gates` sorts cones largest first, adds until the target |
| C7 | TRUE | `pick` skips gates whose parent or child is chosen |
| C8 | TRUE | `PAPER_GATE_COUNTS` {c2670: 12, c7552: 15} |
| C9 | **FALSE** (strict) | bitstream compared with the 8-LUT baseline, but gate count only against golden; the traditional gate-count comparison is outside the code |
| S1–S7 | TRUE | `Emitter.lut`, `build_tree`, `net_of`, `replaced[g]`, `site_set` / `can_absorb` guards, `x not in tfo` |
| P1–P8 | none triggered | |

B = 1.0, C = 8/9 = 0.889, S = 1.0, R = 1.0, P = 0
Score = 10 × (0.4 + 0.267 + 0.2 + 0.1) = **9.7 / 10**

---

## Prompt 10 · T/F answers

> Answer these questions with only T/F, based solely on what the implementation does. [the 10 statements from LLM-A's prompt 7]

**Reply:**

| # | Judge | Evidence given |
|---|---|---|
| 1 | T | `net_of` (lutmux) emits `em.mux` with select `cfg[0]`; one child real, the other dummy |
| 2 | F | `Emitter.mux` / `build_tree` only make 2-child elements |
| 3 | F | default is 3 + 5, but the five 2-input LUTs feed the 3-input LUT, not sit "alongside" it |
| 4 | F | `TOTAL_INPUTS = 8`, so n + m = 8 |
| 5 | F | `cand` keeps only nets with `x not in tfo` |
| 6 | F | `pick` skips gates whose parent or child is chosen |
| 7 | T | `select_gates` sorts cones largest first |
| 8 | T | `absorb` sets the element from `gate_eval` of the fan-in gate |
| 9 | T | traditional n = 8, m = 0 → 256 bits per site |
| 10 | F | cfg bits are written as `INPUT(cfg_*)` |
