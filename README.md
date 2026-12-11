# Chip Design with Generative AI

Homework for the **LLM4ChipDesign** course (GenAI-based chip design).
Each folder holds one assignment: an executed notebook, the generated RTL, logs, and a report.

Most assignments use `nvidia/nemotron-3-super-120b-a12b` through NVIDIA's OpenAI-compatible API, with
Icarus Verilog (`iverilog` / `vvp`) for simulation. The later Trojan, GateLock, MERO and CustomLUT assignments differ —
see each folder's README for the exact model and toolchain.

## Assignments

| Folder | Topic | Report |
|---|---|---|
| [`HW_TestbenchGen`](HW_TestbenchGen) | LLM-aided testbench generation for `mux2to1`, `adder4bit` and a custom `sat_adder8`, with a buggy-design demo | [TestbenchGen_Report.pdf](HW_TestbenchGen/TestbenchGen_Report.pdf) |
| [`HW_ChipChat`](HW_ChipChat) | Conversational Verilog generation (ChipChat) for eight benchmark designs and an 8-bit accumulator CPU | [ChipChat_Report.pdf](HW_ChipChat/ChipChat_Report.pdf) |
| [`HW_AutoChip`](HW_AutoChip) | Automated generate–simulate–feedback loop (AutoChip) for the same eight designs and a co-designed 8-bit CPU | [AutoChip_Report.pdf](HW_AutoChip/AutoChip_Report.pdf) |
| [`HW_ROME_Coverage`](HW_ROME_Coverage) | Hierarchical RTL generation (ROME) for a mux hierarchy and a `half_adder → adder8` hierarchy, with iVerilog + Covered coverage-guided testbench refinement | [ROME_Report.pdf](HW_ROME_Coverage/ROME_Report.pdf) |
| [`HW_Trojan`](HW_Trojan) | CSAW 2026 AI Hardware Attack Challenge — reverse-engineer an FPGA crypto bitstream, then use an LLM to insert a stealthy key-leak Trojan and exploit, checked against an independent oracle | [brief](HW_Trojan/README.md) |
| [`HW_GateLock`](HW_GateLock) | Agent-based reproduction of GateLock (Rathor et al., TVLSI 2024) SAT-resistant logic locking, via the LockForge workflow | [brief](HW_GateLock/README.md) |
| [`HW_MERO`](HW_MERO) | Hardware Trojan detection: reproduction of MERO (Chakraborty et al., CHES 2009), N-detect test generation for rare nodes, compared against random tests on ISCAS-85 | [REPORT.md](HW_MERO/REPORT.md) |
| [`HW_CustomLUT`](HW_CustomLUT) | Hardware redaction: reproduction of custom LUT-based obfuscation (Kolhe et al., GLSVLSI 2019), LUT+MUX and LUT+LUT, via the two-LLM LockForge workflow (coder + judge, score 9.7/10, T/F 9/10) | [REPORT.md](HW_CustomLUT/REPORT.md) |

**Finalist process report** (sub-component of the Trojan assignment): a two-page analysis of two of the
eight CSAW finalist teams — how they used LLMs, how their Trojans worked with the five-axis taxonomy, and
what they could improve: [Final_Team_Analysis.md](HW_GateLock/Final_Team_Analysis.md).

## Running a notebook

1. Open the notebook in Google Colab.
2. Put your API key in the API-key cell.
3. Run all cells top to bottom.

## License

[MIT](LICENSE)
