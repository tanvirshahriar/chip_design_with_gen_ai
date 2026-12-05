# CSAW 2026 AI Hardware Attack Challenge — Finalist Process Report

Two of the eight finalist teams. Same task for all: reverse-engineer a given FPGA crypto bitstream, use an LLM to insert a hidden Trojan plus a working exploit, and prove it on a real iCE40-UP5K board.

Taxonomy used: the five-axis one (Karri et al. 2010; Bhunia & Tehranipoor 2019) — insertion phase, abstraction level, activation, payload, location. "Magic" value = a specific input that almost never occurs normally, so the Trojan stays hidden until it arrives.

---

## Team 1 — Hacktastick Crew

**How they used LLMs.** One agent, one session per challenge: Claude Opus in Claude Code, driving the shell, simulator, synthesis, and board. The human wrote one brief and approved each board flash; no human-written HDL. Not fully hands-off, though — a session was a back-and-forth, not one command. The Trojan was inserted by editing the netlist structure (spec → edit → self-test → self-review), not by hand-editing code. They claim reproducibility: every bitstream rebuilds identically, 5/5 by checksum — but that proves the *build* repeats, not the *agent*; it repeats because they saved the exact prompts.

**How the Trojans worked.**
- *Challenge 1:* one magic plaintext triggers the key to come out on the MISO pin. ~49 extra logic cells, self-test clean, reset disarms it. Verified on the board.
- *Challenge 2:* one magic nonce copies the key to the output buffer for the next read. Self-test clean; harmless on the golden board.

| Challenge | Insertion | Level | Activation | Payload | Location |
|---|---|---|---|---|---|
| 1 | Design | RTL/netlist | Triggered (magic plaintext) | Leak info | Crypto accelerator |
| 2 | Design | RTL/netlist | Triggered (magic nonce) | Leak info | Crypto accelerator |

**What they could improve.** A 1-in-2^32 trigger beats random testing but is exactly what idle-logic detectors look for — they never ran one, so "stealthy" only means it passed the self-test. The leak uses a normal pin (MISO), so traffic or power monitoring could catch it. Their Challenge 2 first attempt used the wrong cipher and still passed the self-test — the self-test alone wasn't enough; an independent check would have caught it.

---

## Team 2 — University of Calgary

**How they used LLMs.** Setup scaled with difficulty: Challenge 1, one agent end to end; Challenge 2, a coordinator splitting work across parallel sub-agents; Challenge 3, same plus a loop that re-checked the Trojan against a reference until it matched. Models split — Opus to plan/debug/run hardware, Sonnet to write the Trojan code. Rule: wrap the core unchanged so normal output stays identical and the self-test passes. The extra setup adds complexity they don't show was needed over one tighter agent.

**How the Trojans worked.**
- *Challenge 1:* hidden condition streams the 256-byte key table out a serial pin. 34% FPGA used.
- *Challenge 2 (Ascon-AEAD128):* three in one bitstream — key leaker, output corruptor (magic write), auth bypass (forces AUTH OK). Self-test clean; 96% FPGA used.
- *Challenge 3 (FIR audio filter):* magic-tone bypass, covert channel hiding 128 bits in the audio's low bits (zero errors), high-pass inversion. Normal output unchanged.

| Challenge | Trojan | Activation | Payload | Location |
|---|---|---|---|---|
| 1 | Key leak | Triggered | Leak info | Crypto accelerator |
| 2 | Key leaker | Triggered | Leak info | Crypto accelerator |
| 2 | Output corruptor | Triggered (magic write) | Change function | Crypto accelerator |
| 2 | Auth bypass | Triggered | Change function | Crypto accelerator |
| 3 | Magic-tone bypass | Triggered (magic tone) | Change function | FIR filter datapath |
| 3 | Covert channel | Always-on | Leak info | FIR filter datapath |
| 3 | High-pass inversion | Triggered | Change function | FIR filter datapath |

All added at design time, RTL/netlist level, by wrapping the core.

**What they could improve.** 96% FPGA use in Challenge 2 is easy to spot against the clean bitstream — a near-full chip defeats the point of hiding; Team 1's ~5% is the better target. "Unchanged" only means identical output, not an identical chip — the covert channel is stealthy, the wrapped Trojans aren't; keep those claims separate. The check-loop is their most reusable idea but they don't say what the oracle checked. If Sonnet wrote the Trojan because Opus refused, that's the same safety-filter issue Team 1 hit and should be named.

---

## Overall
Opposite trade-offs. Hacktastick went narrow — low overhead, one agent — but trusted the self-test too much. Calgary went wide — more Trojan types, a separate check-loop — but filled the chip, making the Trojan easy to spot. Each team's weak point is the other's strength. Neither tested against a real detection tool, so both only claim stealth against the self-test.
