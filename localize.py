#!/usr/bin/env python3
"""Compare known-good and candidate Icarus traces to rank functional RTL divergence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FIELDS = ("cycle", "sample", "valid", "rst_n", "decoded", "scaled", "prev_total", "total")
BOUNDARIES = {
    "offset_decode": (("sample",), "decoded"),
    "times_two": (("decoded",), "scaled"),
    "running_accumulator": (("valid", "rst_n", "scaled", "prev_total"), "total"),
}
CASES = {
    "decode_offset": (1, ("offset_decode",)),
    "scale_bias": (2, ("times_two",)),
    "accum_bias": (3, ("running_accumulator",)),
    "clean": (0, ()),
    "independent_tie": (4, ("offset_decode", "times_two")),
}
TRACE_STIMULUS = ("sample", "valid", "rst_n")
TRACE_CYCLES = 8


def localize(reference, candidate):
    """Rank only direct, observed divergences; expose the reason for abstaining."""
    for name, trace in (("reference", reference), ("candidate", candidate)):
        if not trace or [row["cycle"] for row in trace] != sorted({row["cycle"] for row in trace}):
            raise ValueError(f"{name} trace must contain nonempty, unique, ordered cycles")
    if [r["cycle"] for r in reference] != [r["cycle"] for r in candidate]:
        raise ValueError("traces have different cycle sets")
    observations = {name: {"module": name, "direct_hits": 0, "propagated_hits": 0,
                           "first_direct": None} for name in BOUNDARIES}
    first_output_mismatch = None
    for ref, cand in zip(reference, candidate):
        if any(ref[key] != cand[key] for key in TRACE_STIMULUS):
            raise ValueError(f"different external stimulus at cycle {ref['cycle']}")
        if first_output_mismatch is None and ref["total"] != cand["total"]:
            first_output_mismatch = {"cycle": ref["cycle"], "reference": ref["total"],
                                     "candidate": cand["total"]}
        for name, (inputs, output) in BOUNDARIES.items():
            if ref[output] == cand[output]:
                continue
            row = observations[name]
            if any(ref[key] != cand[key] for key in inputs):
                row["propagated_hits"] += 1
                continue
            row["direct_hits"] += 1
            if row["first_direct"] is None:
                row["first_direct"] = {"cycle": ref["cycle"], "matched_inputs":
                                       {key: ref[key] for key in inputs}, "output": output,
                                       "reference": ref[output], "candidate": cand[output]}
    ranking = sorted(observations.values(), key=lambda r: (-r["direct_hits"], r["module"]))
    if ranking[0]["direct_hits"] == 0:
        verdict = "no_direct_evidence" if any(row["propagated_hits"] for row in ranking) else "clean"
        leaders = []
    else:
        leaders = [row["module"] for row in ranking if row["direct_hits"] == ranking[0]["direct_hits"]]
        verdict = "localized" if len(leaders) == 1 else "ambiguous"
    return {"verdict": verdict, "winner": leaders[0] if len(leaders) == 1 else None, "leaders": leaders,
            "ranked_modules": ranking, "first_output_mismatch": first_output_mismatch,
            "output_only_guess": "running_accumulator" if first_output_mismatch else None}


def invoke(command, timeout, cwd):
    try:
        return subprocess.run(command, cwd=cwd, timeout=timeout, check=True, capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(exc.stderr.strip() or exc.stdout.strip() or str(exc)) from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(str(exc)) from exc


def simulate(mode, workdir, tools, timeout):
    iv, vvp = tools
    image = workdir / f"mode-{mode}.vvp"
    invoke([iv, "-g2012", "-s", "trace_tb", f"-Ptrace_tb.MODE={mode}", "-o", str(image),
            str(ROOT / "rtl/pipeline.sv"), str(ROOT / "rtl/trace_tb.sv")], timeout, workdir)
    stdout = invoke([vvp, str(image)], timeout, workdir)
    trace = []
    for line in stdout.splitlines():
        if not line.startswith("TRACE "):
            continue
        fields = line.split()[1:]
        if len(fields) != len(FIELDS) or not all(value.isdecimal() for value in fields):
            raise RuntimeError(f"malformed trace row: {line}")
        trace.append(dict(zip(FIELDS, map(int, fields))))
    if [row["cycle"] for row in trace] != list(range(TRACE_CYCLES)):
        raise RuntimeError("simulation did not emit all expected trace rows")
    return trace


def score(results):
    singles = [r for r in results if len(r["injected_modules"]) == 1]
    negatives = [r for r in results if not r["injected_modules"]]
    ambiguous = [r for r in results if len(r["injected_modules"]) > 1]
    return {
        "single_fault_fixtures": len(singles),
        "trace_top1_correct": sum(r["winner"] in r["injected_modules"] for r in singles),
        "output_only_top1_correct": sum(r["output_only_guess"] in r["injected_modules"] for r in singles),
        "clean_controls": len(negatives),
        "clean_abstentions": sum(r["verdict"] == "clean" and r["winner"] is None for r in negatives),
        "ambiguous_controls": len(ambiguous),
        "correct_tie_abstentions": sum(r["verdict"] == "ambiguous" and
                                      set(r["leaders"]) == set(r["injected_modules"])
                                      for r in ambiguous),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", choices=tuple(CASES), action="append",
                    help="select a named fixture; repeat for multiple fixtures")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--timeout", type=float, default=10)
    args = ap.parse_args()
    if not 0 < args.timeout < float("inf"):
        ap.error("timeout must be finite and positive")
    tools = tuple(shutil.which(name) for name in ("iverilog", "vvp"))
    if not all(tools):
        print("Icarus Verilog is required (iverilog and vvp on PATH).", file=sys.stderr)
        return 2
    tools = tuple(str(Path(path).absolute()) for path in tools)
    try:
        with tempfile.TemporaryDirectory(prefix="rtl-triage-") as folder:
            ref = simulate(0, Path(folder), tools, args.timeout)
            results = []
            for case in dict.fromkeys(args.case or CASES):
                mode, injected = CASES[case]
                candidate = simulate(mode, Path(folder), tools, args.timeout)
                result = localize(ref, candidate)
                results.append({"case": case, "injected_modules": list(injected), **result,
                                "candidate_trace": candidate})
    except (ValueError, RuntimeError) as exc:
        print(f"Simulation error: {exc}", file=sys.stderr)
        return 2
    summary = score(results)
    success = (summary["single_fault_fixtures"] == summary["trace_top1_correct"]
               and summary["clean_controls"] == summary["clean_abstentions"]
               and summary["ambiguous_controls"] == summary["correct_tie_abstentions"])
    if args.json:
        print(json.dumps({"summary": summary, "reference_trace": ref, "cases": results,
                          "expected_outcomes_observed": success}, indent=2))
    else:
        for r in results:
            print(f"{r['case']:18} {r['verdict']:12} "
                  f"trace: {', '.join(r['leaders']) or 'no culprit'}; "
                  f"output-only: {r['output_only_guess'] or 'no culprit'}")
            for row in r["ranked_modules"]:
                if row["first_direct"]:
                    detail = row["first_direct"]
                    print(f"  cycle {detail['cycle']}: {row['module']} {detail['output']} "
                          f"{detail['reference']} -> {detail['candidate']} "
                          f"with matching {detail['matched_inputs']}")
        print(f"Trace top-1: {summary['trace_top1_correct']}/{summary['single_fault_fixtures']}; "
              f"output-only top-1: {summary['output_only_top1_correct']}/{summary['single_fault_fixtures']}; "
              f"clean abstentions: {summary['clean_abstentions']}/{summary['clean_controls']}; "
              f"correct tie abstentions: {summary['correct_tie_abstentions']}/{summary['ambiguous_controls']}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
