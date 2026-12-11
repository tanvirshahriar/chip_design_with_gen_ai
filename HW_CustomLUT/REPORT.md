# Report — Custom LUT-based Obfuscation (Hardware Redaction)

**Paper:** G. Kolhe et al., "On Custom LUT-based Obfuscation," GLSVLSI 2019 (HR sheet #2, fine-grain).
**Author:** Tanvir Shahriar · **Course:** GenAI based Chip Design · **Workflow:** LockForge, LLM-A coder + LLM-B judge.

## 1. Scheme

Plain LUT obfuscation needs about 8-input LUTs to resist the SAT attack, and that is expensive. The paper builds the same 8-input block cheaply. A selected gate becomes a small n-input LUT, and its inputs go through m extra 2-input elements, so n + m = 8.
- **LUT+MUX 4+4:** 2:1 MUXes pick the real signal or a dummy wire.
- **LUT+LUT 3+5:** the MUXes become 2-input LUTs that can also absorb the fan-in gate.

The configuration (LUT contents, MUX selects, small-LUT contents) is the secret. Gates come from output fan-in cones, largest first, with no two connected gates replaced.

## 2. What I built

- `lut_obf.py`: one file with a fixed CLI. Golden BENCH in, redacted BENCH plus `key.json` out. Every config bit is a new primary input. Three variants: `lutmux`, `lutlut`, and the `traditional` 8-input-LUT baseline.
- `tests/check.py`: an independent checker. B1 SAT-miter equivalence, B2 wrong-key corruption, B3 no loops, B4 key inputs.
- `CustomLUT_BCSRP.yaml`: 4 B, 9 C, 7 S items and 8 penalties, each tied to a paper section.

## 3. Bottlenecks and replacements

| Bottleneck | Replacement |
|---|---|
| PDF download blocked in the workspace | Read the author's copy through a web-fetch extraction. Garbled Alg. 1 pseudocode → followed the paper's prose. |
| MTJ LUT cells, synthesis PPA | LUT modeled as a MUX tree in AND/OR/NOT, isolated in one class (`Emitter`) so a real cell library can plug in. Overhead reported as bitstream bits and gate count. |
| SAT-attack runs on a 50-node cluster, 10-day timeout | Not reproduced; not in the course evidence list. |
| B12, AES, DES, FIR, IIR benchmarks | Open ISCAS-85 set plus s27. |
| Paper silent on n/m meaning, which leaves are real, 2-input LUT function, eligible gates, etc. | 10 logged assumptions (A1–A10 in `logs/concepts.json`). Main one: each 2-input element turns one leaf into two, so leaves = n + m = 8, matching every split in Table 3. |

## 4. Results

- **Correctness:** 30/30 runs pass. The SAT miter proves equivalence with the correct bitstream. 100/100 wrong bitstreams corrupt the outputs on every run. A wrong `correct_key` makes the checker fail, as it should.
- **Bitstream per site:** 256 bits (8-input LUT) → 20 (LUT+MUX, 12.8x smaller) or 28 (LUT+LUT, 9.1x smaller).
- **Gate overhead on c7552 (15 sites):** traditional adds 11,580 gates, LUT+MUX adds 960 (about 12x fewer), LUT+LUT adds 1,170. This matches the paper's direction (it reports about 8x less area and 3x less power), though my metric is gate count, not MTJ area.

## 5. LockForge validation

| | Result | Bar |
|---|---|---|
| Judge score (LLM-B, code only) | 9.7 / 10 | ≥ 8 |
| True/false | 9 / 10 | ≥ 8 |
| Local runs | 30 / 30 | all pass |

Accepted on the first judge round. The judge rebuilt the scheme from the code alone. It marked one checklist item FALSE (C9: gate count against the traditional baseline is not computed inside one run) and missed one T/F item caused by my ambiguous wording ("together with").

## 6. Limitations

- No SAT-attack resiliency numbers, so the paper's security claim is argued, not measured.
- With non-default n/m splits, not every LUT input gets an element (breadth-first fill).
- If no dummy candidate exists, a real net is reused as a dummy. This never happened in these runs.
- A pass does not prove every detail matches the paper. The ambiguity log lists where I had to guess.
