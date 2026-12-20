# RTL Root-Cause Localizer

**The first wrong output tells you that the design failed, not necessarily where it failed.** This runnable demo compares passing and failing Icarus Verilog traces and ranks modules that produced different outputs despite receiving the same observed inputs.

## Measured result

**Found the implicated module in 3/3 single-fault fixtures; an output-only heuristic found 1/3.** The localizer also abstained on the clean control and tied rather than guessing on a two-fault control. These are deliberately planted, small functional defects, not representative production benchmarks.

| Fixture | Localizer verdict | Earliest direct observation |
| --- | --- | --- |
| Decode offset | `offset_decode` | Cycle 1, same sample 5, decoded 8 → 9 |
| Scale bias | `times_two` | Cycle 3, same value 10, scaled 20 → 21 |
| Accumulator bias | `running_accumulator` | Cycle 4, same previous total 44 and increment 14, total 58 → 59 |
| Clean reference | Abstains: no divergence | None |
| Independent decode and scale faults | Abstains: tied suspects | Direct evidence for decode and scale on different cycles |

For a quick example, the decode fault changes the final total from 24 to 26 at cycle 1. An endpoint-only view blames the accumulator because it drives that output. The internal trace shows that the decoder had already emitted the wrong value while its input was unchanged.

[Captured evidence: all five candidate traces, the reference trace and ranked module observations](evidence/report.json).

## Reproduce

Requires Python 3.9+ and Icarus Verilog (`iverilog` plus `vvp` on PATH). On Debian/Ubuntu/WSL install `iverilog` via apt; on macOS use `brew install icarus-verilog`. No Python dependencies or model credentials are needed.

```sh
python3 localize.py
python3 localize.py --case decode_offset --json
python3 localize.py --json > report.json
python3 -m unittest discover -s tests -v
```

The CLI exits 0 when selected fixture expectations hold, 1 for a localization mismatch and 2 for setup or simulation errors. The GitHub Actions definition runs these tests and verifies that the generated evidence matches the checked-in report; those commands were run locally on Icarus Verilog 12.0. A hosted CI result is not claimed here.

## How ranking works

1. Simulate a known-good three-module pipeline and each candidate using the same eight input cycles and reset.
2. Compare module observations at aligned cycle boundaries. For the stateful accumulator, the comparison includes control signals and the pre-edge accumulator state as inputs.
3. If a module output disagrees while all observed inputs agree, count one **direct hit**. If an input already disagrees, report it as **propagated** evidence and do not add a direct hit. Record the first direct event with cycle, matched input values and differing output values.
4. Rank modules by direct-hit count. Return no winner for equal top scores, clean traces, or a mismatch with no direct evidence. The baseline receives only the mismatching final output and guesses its driving module.

The labels are used for scoring after localization, not during ranking. The code uses explicit boundary maps for this fixture, not automatic netlist discovery. A different build, input sequence, reset alignment, missing signal, or hidden state can change or obscure the result. Matching observed inputs is not proof that the selected module is the ultimate cause; the tool ranks evidence for a debugger to inspect.

## Context

Silimate's [SMDB release note](https://www.silimate.com/blog/2025-year-end-review) describes its root-cause debugger. In a [founder interview](https://semiwiki.com/eda/371696-ceo-interview-with-ann-wu-and-akash-levy-of-silimate/), Ann Wu and Akash Levy describe debug cases where the cause is far from the observed failure. This project explores a related question with original educational RTL: can trace evidence distinguish the source of a mismatch from its downstream symptom? It is not an integration with, benchmark of, or bug report about Silimate's tools.

For the next step after localization, see the companion [reset regression case](https://github.com/teambugbusters00/RTL-PATCH-FIX-REGRESSION---GATE/tree/silimate-reset-regression/rtl-patch-two-track).
