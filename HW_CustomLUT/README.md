# Custom LUT-based Obfuscation — Redaction Reproduction (LockForge)

Reproduction of:
**G. Kolhe, S. Manoj P D, S. Rafatirad, H. Mahmoodi, A. Sasan, H. Homayoun, "On Custom LUT-based Obfuscation," GLSVLSI 2019, pp. 477–482.** [doi.org/10.1145/3299874.3319496](https://doi.org/10.1145/3299874.3319496)
HR sheet: fine-grain (LUT-based) paper #2.

Built with the LockForge two-LLM workflow:
- **LLM-A (coder, has the paper):** [logs/LLM-A_coder.md](logs/LLM-A_coder.md)
- **LLM-B (judge, code only, separate chat, different model):** [logs/LLM-B_judge.md](logs/LLM-B_judge.md)

Every prompt and reply is in those two logs.

## Paper idea

Plain LUT obfuscation needs big LUTs (about 8 inputs) to survive the SAT attack. That costs a lot of area and power.

The paper keeps the 8-input "look" but builds it cheaply. A selected gate becomes a small n-input LUT. Each LUT input is fed through extra 2-input elements, so the block still has n + m = 8 input signals.
- **LUT+MUX (4+4):** each LUT input sits behind a 2:1 MUX that picks the real signal or a dummy wire. The select is a key bit.
- **LUT+LUT (3+5):** the MUXes become 2-input LUTs. These can act as a MUX or absorb the gate feeding the LUT.

The secret is the configuration: LUT contents plus MUX selects / small-LUT contents. Gates are chosen from output fan-in cones, largest cones first, never two connected gates in a row.

## What is implemented

| File | What it does |
|---|---|
| `lut_obf.py` | The scheme, one file, fixed CLI. Gate selection (Alg. 1), custom LUT build (`lutmux`, `lutlut`), plus the `traditional` 8-input-LUT baseline. Every config bit becomes a new primary input `cfg_*`. |
| `tests/check.py` | Independent checker. B1 correct-bitstream equivalence (SAT miter), B2 wrong-bitstream corruption, B3 no loops, B4 config bits are the new inputs. |
| `CustomLUT_BCSRP.yaml` | BCSRP checklist (LockForge format), every item cites the paper. |
| `run_experiments.sh` | All benchmarks x all variants, writes `results.csv`. |
| `benchmarks/` | Golden netlists: `s27` (ISCAS-89) and ISCAS-85 `c432`–`c7552`. |
| `Redacted/` | Redacted netlists. |
| `keys/` | Bitstreams (`correct_key`) and stats, kept separately from the netlists. |
| `logs/` | LLM-A and LLM-B prompt/reply logs, `concepts.json`, the execution report given to the judge. |
| `REPORT.md` | Short report: method, bottlenecks and substitutes, results, judge outcome. |

## How to run

```bash
pip install python-sat
./run_experiments.sh
```

About 16 seconds on a laptop CPU.

Single run:
```bash
python lut_obf.py --in benchmarks/c7552.bench --out Redacted/c7552_lutmux.bench --key-out keys/c7552_lutmux.key.json --seed 7 --variant lutmux
python tests/check.py --golden benchmarks/c7552.bench --redacted Redacted/c7552_lutmux.bench --key keys/c7552_lutmux.key.json
```

Options: `--variant lutmux|lutlut|traditional`, `--lut-size N`, `--elements M`, `--num-gates G`. Defaults follow the paper: 4+4, 3+5, 8+0, and the gate counts from Table 1 (C2670 = 12, C7552 = 15, others 10).

## Results

**Correctness (B1–B4):** 30/30 runs pass (10 benchmarks x 3 variants).
- Correct bitstream: SAT miter proves the redacted netlist equals the golden one.
- Wrong bitstream: 100/100 random wrong keys corrupt the outputs on every run, on 58–96% of patterns.
- No loops; config bits are exactly the new inputs.
- Negative control: a wrong `correct_key` makes B1 fail, so the checker can catch errors.

**Bitstream size per site (the paper's optimization):**

| Variant | LUT bits | Element bits | Total | vs 8-input LUT |
|---|---|---|---|---|
| Traditional 8-input LUT | 256 | 0 | 256 | 1x |
| LUT+MUX 4+4 | 16 | 4 | **20** | **12.8x smaller** |
| LUT+LUT 3+5 | 8 | 20 | **28** | **9.1x smaller** |

**Gate count (golden → redacted):**

| Bench | Sites | Golden | Traditional | LUT+MUX | LUT+LUT |
|---|---|---|---|---|---|
| s27   | 5  | 13   | 3873  | 333  | 403  |
| c432  | 10 | 160  | 7880  | 800  | 938  |
| c499  | 10 | 202  | 7922  | 842  | 977  |
| c880  | 10 | 383  | 8103  | 1023 | 1160 |
| c1355 | 10 | 546  | 8266  | 1186 | 1326 |
| c1908 | 10 | 880  | 8600  | 1520 | 1658 |
| c2670 | 12 | 1193 | 10457 | 1961 | 2128 |
| c3540 | 10 | 1669 | 9389  | 2309 | 2446 |
| c5315 | 10 | 2307 | 10027 | 2947 | 3085 |
| c7552 | 15 | 3512 | 15092 | 4472 | 4682 |

On c7552 the traditional scheme adds 11,580 gates; LUT+MUX adds 960 (about 12x fewer) and LUT+LUT adds 1,170. This is the paper's main claim: same 8-input size, much lower overhead.

s27 only gets 5 of 10 sites: it has 10 gates and the no-back-to-back rule blocks the rest.

**LockForge acceptance:**

| Check | Result | Bar |
|---|---|---|
| Judge score (LLM-B, BCSRP) | **9.7 / 10** | ≥ 8 |
| True/false | **9 / 10** | ≥ 8 |
| Local runs | **30 / 30 pass** | all |

Lost points: C9 (the code compares bitstream bits with the 8-LUT baseline, but gate count only with the golden netlist; the traditional comparison comes from running both variants) and T/F #3 (ambiguous wording in my question). Details in the logs.

## Bottlenecks and substitutes

- **Paper PDF:** this workspace could not download it (host blocked). LLM-A read the author's copy through a web-fetch extraction. Alg. 1's pseudocode came through garbled, so selection follows the paper's prose.
- **MTJ-based LUT cells and PPA synthesis:** not available. Each LUT is modeled as a MUX tree written in AND/OR/NOT, so any BENCH checker reads it. Overhead is reported as bitstream bits and gate count, not area/power. The structure is built in one place (`Emitter`), so a real cell library can replace it.
- **SAT-attack resiliency (paper's 10-day cluster runs):** not reproduced. The course evidence list asks for correct/wrong-bitstream behaviour and bitstream size, not a SAT attack.
- **Benchmarks:** paper uses C2670, C7552, B12, AES, DES, FIR, IIR. We use the open ISCAS-85 set plus s27. B12 and the OpenCores/CEP designs are not included.
- **Paper gaps** (n/m meaning, which leaves are real, what the 2-input LUTs compute, etc.): every assumption is listed in [logs/concepts.json](logs/concepts.json) and the LLM-A log.

## Demo (5-minute video)

1. Show the paper idea (Section above) and the HR sheet entry.
2. `python lut_obf.py ... --variant lutmux` on `s27`; open `Redacted/s27_lutmux.bench` and point at the `cfg_*` inputs and a MUX tree.
3. `python tests/check.py ...` → B1–B4 PASS. Then the negative control (wrong key → FAIL).
4. `./run_experiments.sh` → 30/30 PASS; show the bitstream and gate-count tables.
5. Show the judge log: score 9.7, T/F 9/10.
