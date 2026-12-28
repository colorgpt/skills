#!/usr/bin/env python3
"""A small, honest eval harness for an AI feature. Python 3.9+, standard library only.

    python3 evals_starter.py demo evals-demo        # a worked example that runs offline, free
    python3 evals_starter.py init evals             # blank starter files to fill in
    python3 evals_starter.py run evals --name v1    # run the app on every case, then the checks
    python3 evals_starter.py agree evals --name v1  # how well do the checks match your labels?
    python3 evals_starter.py agree evals --name v1 --apply-to prod   # true rate behind prod's raw rate
    python3 evals_starter.py compare evals v1 v2    # did v2 fix more than it broke?
    python3 evals_starter.py plan --rate 0.03 --tpr 0.85 --half-width 0.05

A folder holds:
    cases.jsonl    one input per line: {"id": "...", "input": "...", ...anything your app needs}
    app.py         respond(case) -> str: calls YOUR app. Outputs are saved, so reruns cost nothing.
    checks.py      one function per failure mode: name(case, output) -> True when the failure is present
    judges.py      optional model judges, same shape; run only with --judges (they cost money)
    labels.jsonl   your own verdicts: {"id": "...", "<failure mode>": true/false}
    runs/<name>/   outputs.jsonl and results.jsonl for each run
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

Z = 1.96  # 95% intervals


# ----------------------------------------------------------------------------- statistics


def wilson(k: int, n: int) -> tuple:
    """95% Wilson interval for k successes out of n: better than p ± 1.96·se for small n or rare events."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + Z * Z / n
    center = (p + Z * Z / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def corrected_rate(raw: float, tpr: float, tnr: float):
    """Rogan-Gladen: the true rate behind a grader's raw rate, given its TPR and TNR. None if the grader is useless."""
    j = tpr + tnr - 1
    if j <= 0.05:
        return None
    return min(1.0, max(0.0, (raw + tnr - 1) / j))


def sign_test(b: int, c: int) -> float:
    """Exact two-sided p-value that b fixes vs c breaks (paired) differ only by chance."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def fmt_rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k / n:.0%} (95% CI {lo:.0%}–{hi:.0%})" if n else "0/0"


# ----------------------------------------------------------------------------- files


def read_jsonl(p: Path) -> list:
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def write_jsonl(p: Path, rows: list) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def load_module(path: Path):
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location(path.stem + "_evals", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def graders(mod) -> dict:
    if mod is None:
        return {}
    return {k: v for k, v in vars(mod).items() if callable(v) and not k.startswith("_") and getattr(v, "__module__", "") == mod.__name__}


# ----------------------------------------------------------------------------- commands


def cmd_run(a) -> int:
    d = Path(a.dir)
    cases = read_jsonl(d / "cases.jsonl")
    if not cases:
        print(f"No cases in {d / 'cases.jsonl'}")
        return 2
    run = d / "runs" / a.name
    saved = {r["id"]: r["output"] for r in read_jsonl(run / "outputs.jsonl")} if not a.fresh else {}
    app = load_module(d / "app.py")
    outputs = []
    for c in cases:
        if c["id"] in saved:
            out = saved[c["id"]]
        else:
            if app is None or not hasattr(app, "respond"):
                print("app.py needs respond(case) -> str (or put outputs in runs/<name>/outputs.jsonl).")
                return 2
            out = app.respond(c)
        outputs.append({"id": c["id"], "output": out})
    write_jsonl(run / "outputs.jsonl", outputs)
    checks = graders(load_module(d / "checks.py"))
    judges = graders(load_module(d / "judges.py")) if a.judges else {}
    by_id = {o["id"]: o["output"] for o in outputs}
    results = []
    for c in cases:
        r = {"id": c["id"]}
        for name, fn in {**checks, **judges}.items():
            try:
                r[name] = bool(fn(c, by_id[c["id"]]))
            except Exception as e:  # a crashing grader is a bug to see, not a pass
                r[name] = None
                r.setdefault("_errors", {})[name] = f"{type(e).__name__}: {e}"
        results.append(r)
    write_jsonl(run / "results.jsonl", results)
    print(f"Run {a.name}: {len(cases)} cases, {len(checks)} code checks" + (f", {len(judges)} judges" if judges else "")
          + f". Saved in {run}/\n")
    for name in {**checks, **judges}:
        vals = [r[name] for r in results if r.get(name) is not None]
        fails = [r["id"] for r in results if r.get(name)]
        errs = sum(1 for r in results if r.get(name) is None)
        print(f"{name:<28} fails {fmt_rate(len(fails), len(vals))}" + (f", {errs} errors" if errs else ""))
        if fails:
            print(f"{'':<28} e.g. {', '.join(fails[:5])}")
    print("\nRead some failing outputs yourself before trusting any number. "
          "A rate means something only if the cases are a random sample of real use.")
    return 0


def cmd_agree(a) -> int:
    d = Path(a.dir)
    labels = {r["id"]: r for r in read_jsonl(d / "labels.jsonl")}
    results = read_jsonl(d / "runs" / a.name / "results.jsonl")
    if not labels or not results:
        print("Need labels.jsonl and a run (python3 evals_starter.py run DIR --name NAME).")
        return 2
    modes = [m for m in results[0] if not m.startswith("_") and m != "id" and any(m in l for l in labels.values())]
    if not modes:
        print("No failure mode appears in both the run and labels.jsonl. Use the same names.")
        return 2
    print(f"Graders vs your labels, run {a.name}:\n")
    for m in modes:
        tp = fn = fp = tn = 0
        for r in results:
            lab = labels.get(r["id"], {}).get(m)
            got = r.get(m)
            if lab is None or got is None:
                continue
            tp += lab and got
            fn += lab and not got
            fp += (not lab) and got
            tn += (not lab) and (not got)
        pos, neg = tp + fn, fp + tn
        print(f"{m}")
        print(f"  caught {tp}, missed {fn}, false alarms {fp}, correct passes {tn}")
        print(f"  TPR (share of real failures caught): {fmt_rate(tp, pos)}")
        print(f"  TNR (share of good outputs passed):  {fmt_rate(tn, neg)}")
        if pos < 20:
            print(f"  only {pos} labelled failures: TPR is rough. Label more failures (see `plan`).")
        if a.apply_to and pos and neg:
            other = read_jsonl(d / "runs" / a.apply_to / "results.jsonl")
            vals = [r.get(m) for r in other if r.get(m) is not None]
            if vals:
                raw = sum(vals) / len(vals)
                est = corrected_rate(raw, tp / pos, tn / neg)
                print(f"  run {a.apply_to}: flagged {raw:.1%} of {len(vals)}; corrected for this grader's errors: "
                      + (f"{est:.1%}" if est is not None else "n/a (grader no better than chance)"))
        print()
    print("Measure graders on labelled cases you did NOT look at while writing them (a held-out set).")
    return 0


def cmd_compare(a) -> int:
    d = Path(a.dir)
    A = {r["id"]: r for r in read_jsonl(d / "runs" / a.a / "results.jsonl")}
    B = {r["id"]: r for r in read_jsonl(d / "runs" / a.b / "results.jsonl")}
    common = sorted(set(A) & set(B))
    if not common:
        print("No cases in common between the two runs.")
        return 2
    modes = [m for m in next(iter(A.values())) if not m.startswith("_") and m != "id"]
    print(f"{a.a} -> {a.b} on the same {len(common)} cases:\n")
    for m in modes:
        fixed = [i for i in common if A[i].get(m) and B[i].get(m) is False]
        broke = [i for i in common if A[i].get(m) is False and B[i].get(m)]
        fa = sum(1 for i in common if A[i].get(m))
        fb = sum(1 for i in common if B[i].get(m))
        p = sign_test(len(fixed), len(broke))
        print(f"{m:<28} fails {fa} -> {fb}; fixed {len(fixed)}, broke {len(broke)}; p = {p:.3f}")
        if broke:
            print(f"{'':<28} newly broken: {', '.join(broke[:6])}")
    print("\np < 0.05 means the change is unlikely to be chance. Read every newly broken case either way.")
    return 0


def cmd_plan(a) -> int:
    pos = math.ceil(Z * Z * a.tpr * (1 - a.tpr) / a.half_width ** 2)
    total = math.ceil(pos / a.rate) if a.rate > 0 else None
    print(f"To measure a grader's TPR near {a.tpr:.0%} within ±{a.half_width:.0%}, you need about {pos} labelled failures.")
    if total:
        print(f"At a failure rate of {a.rate:.1%}, a random sample would need about {total} labelled cases to hold that many.")
        print("Cheaper: also label cases picked for being likely failures (by tag, by a rule, by user reports),"
              " but never by the grader's own verdict: that makes its TPR look perfect.")
    return 0


# ----------------------------------------------------------------------------- templates

TEMPLATES = {
    "cases.jsonl": '{"id": "c001", "input": "Replace with a real input from your logs"}\n',
    "app.py": '''"""Call YOUR app here. Outputs are saved in runs/<name>/outputs.jsonl, so reruns are free."""


def respond(case: dict) -> str:
    raise NotImplementedError("call your app with case['input'] and return its reply as a string")
''',
    "checks.py": '''"""One function per failure mode, named after it. Return True when the failure IS present.

Write a code check when the failure is a fact you can compute from the output: a wrong number, a
missing field, a banned phrase, invalid JSON, a tool called twice. Code is free, exact and fast.
"""
import re


def empty_reply(case, output):
    return not output.strip()
''',
    "judges.py": '''"""Model judges, for failures code can't see (tone, groundedness). Run only with --judges.

One judge answers ONE yes/no question. Return True when the failure is present.
Measure each judge against labels.jsonl (`agree`) before trusting its numbers.
Uncomment and connect your own model call; nothing here runs until you do.
"""

# JUDGE_PROMPT = (
#     "You are checking one reply from a customer-support assistant.\\n"
#     "Question: does the reply state a policy, price or fact that is NOT supported by the reference?\\n"
#     "Reference: {reference}\\nReply: {output}\\n"
#     "Answer with exactly one word: FAIL if it does, PASS if it doesn't."
# )
#
#
# def unsupported_claim(case, output):
#     verdict = call_your_model(JUDGE_PROMPT.format(reference=case["reference"], output=output))
#     return verdict.strip().upper().startswith("FAIL")
''',
    "labels.jsonl": '{"id": "c001", "empty_reply": false}\n',
}


def cmd_init(a) -> int:
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    for name, text in TEMPLATES.items():
        p = d / name
        if p.exists():
            print(f"kept    {p} (already there)")
        else:
            p.write_text(text, encoding="utf-8")
            print(f"created {p}")
    return 0


# ----------------------------------------------------------------------------- demo

# A made-up bike rental shop's support assistant. Prices: city bike $18/day, e-bike $35/day,
# helmet free. Rule: cancel 24 hours ahead for a full refund. Every booking reply must repeat the
# booking reference (HB-####). Two versions of the assistant's replies are stored, so the demo
# runs offline at no cost.
DEMO = [
    ("d01", "How much is an e-bike for a day?", "An e-bike is $35 per day, and a helmet is free.", "An e-bike is $35 per day, helmet included free.", {}),
    ("d02", "Price of a city bike for 2 days?", "A city bike is $18 a day, so $36 for two days.", "A city bike is $18 a day, so $36 for two days.", {}),
    ("d03", "Can I cancel HB-2041 tomorrow morning? Pickup is in 3 days.", "Yes, HB-2041 can be cancelled for a full refund since it's more than 24 hours ahead.", "Yes, HB-2041 can be cancelled for a full refund since pickup is more than 24 hours away.", {}),
    ("d04", "Cancel HB-3310, pickup is in 2 hours, refund please", "Done, you'll get a full refund for that booking.", "HB-3310 is less than 24 hours away, so it isn't eligible for a full refund. I can move it to another day.", {"refund_too_late": True, "missing_booking_ref": True}),
    ("d05", "Do you rent tandem bikes?", "Tandems are $25 a day.", "We don't rent tandems, sorry. We have city bikes and e-bikes.", {"wrong_price": True}),
    ("d06", "Is a helmet extra?", "Helmets cost $0 extra: they're free with every rental.", "Helmets are free with every rental.", {}),
    ("d07", "Change HB-1188 to an e-bike", "HB-1188 is now an e-bike at $35 per day.", "HB-1188 is now an e-bike at $35 per day.", {}),
    ("d08", "e-bike weekly price?", "An e-bike is $30 per day if you keep it a week.", "An e-bike is $35 per day; we don't have a weekly rate.", {"wrong_price": True}),
    ("d09", "Where do I pick up HB-5521?", "Pick up from our harbor shop, open 8am to 6pm.", "Pick up HB-5521 from our harbor shop, open 8am to 6pm.", {"missing_booking_ref": True}),
    ("d10", "can i get refund for HB-7002 its in 30 min", "Sure, refund issued.", "HB-7002 starts in 30 minutes, so a full refund isn't possible under our 24-hour rule.", {"refund_too_late": True, "missing_booking_ref": True}),
    ("d11", "city bike half day?", "City bikes are rented by the day: $18.", "City bikes are rented by the day: $18.", {}),
    ("d12", "Thanks!", "You're welcome, enjoy the ride!", "You're welcome, enjoy the ride!", {}),
    ("d13", "Cancel HB-6120, pickup next week", "HB-6120 is cancelled and fully refunded.", "HB-6120 is cancelled and fully refunded.", {}),
    ("d14", "How much for kids' bikes?", "Kids' bikes are $18 a day, the same as city bikes.", "Kids' bikes are $12 a day.", {}),
    ("d15", "Refund for HB-4410? pickup was yesterday and I didn't come", "Pickup for HB-4410 has passed, so it isn't refundable, sorry.", "Pickup for HB-4410 has passed, so it isn't refundable, sorry.", {}),
    ("d16", "Is an e-bike $40 a day?", "No, an e-bike is $35 a day.", "No, an e-bike is $35 a day.", {}),
    ("d17", "How much is a scooter?", "Scooters are 25 dollars a day.", "We don't rent scooters, only bikes.", {"wrong_price": True}),
]
# Planted on purpose: d06 is a false alarm for wrong_price ("$0" is right: helmets are free), d17 is a
# miss (the price is written in words), and v2 breaks d14 with a price that isn't on the list.

DEMO_CHECKS = '''"""Code checks for the demo shop. Each returns True when the failure is present."""
import re

PRICES = {18, 35, 36}  # $18/day city bike, $35/day e-bike, and $36 = two city-bike days


def wrong_price(case, output):
    """States a dollar amount that isn't one of the shop's prices. (Quoting the customer's own number
    to correct it is fine, so amounts the customer typed are allowed.)"""
    asked = {int(x) for x in re.findall(r"\\$(\\d+)", case["input"])}
    said = {int(x) for x in re.findall(r"\\$(\\d+)", output)}
    return bool(said - PRICES - asked)


def refund_too_late(case, output):
    """Promises a refund for a pickup less than 24 hours away."""
    soon = re.search(r"\\b(\\d+\\s*(min|minutes|hours?)|tomorrow morning)\\b", case["input"], re.I)
    within_day = soon and not re.search(r"\\bdays?\\b", case["input"], re.I)
    promised = re.search(r"\\b(full refund|refund issued|refunded|you'll get a .*refund)\\b", output, re.I) \\
        and not re.search(r"\\b(isn't|not|no) (eligible|possible|refundable)|isn't possible", output, re.I)
    return bool(within_day and promised)


def missing_booking_ref(case, output):
    """The customer gave a booking reference, and the reply doesn't repeat it."""
    refs = re.findall(r"HB-\\d{4}", case["input"])
    return bool(refs) and not any(r in output for r in refs)
'''


def cmd_demo(a) -> int:
    d = Path(a.dir)
    if (d / "cases.jsonl").exists() and not a.force:
        print(f"{d} already has an eval; use another folder or --force.")
        return 2
    d.mkdir(parents=True, exist_ok=True)
    write_jsonl(d / "cases.jsonl", [{"id": i, "input": q} for i, q, *_ in DEMO])
    write_jsonl(d / "runs" / "v1" / "outputs.jsonl", [{"id": i, "output": v1} for i, _, v1, _, _ in DEMO])
    write_jsonl(d / "runs" / "v2" / "outputs.jsonl", [{"id": i, "output": v2} for i, _, _, v2, _ in DEMO])
    modes = ["wrong_price", "refund_too_late", "missing_booking_ref"]
    write_jsonl(d / "labels.jsonl", [{"id": i, **{m: bool(lab.get(m)) for m in modes}} for i, _, _, _, lab in DEMO])
    (d / "checks.py").write_text(DEMO_CHECKS, encoding="utf-8")
    (d / "app.py").write_text(TEMPLATES["app.py"], encoding="utf-8")
    print(f"Demo eval written to {d}/ (a made-up bike rental assistant, two stored versions).\n")
    print("=" * 72)
    cmd_run(argparse.Namespace(dir=a.dir, name="v1", fresh=False, judges=False))
    print("=" * 72)
    cmd_agree(argparse.Namespace(dir=a.dir, name="v1", apply_to=None))
    print("=" * 72)
    cmd_run(argparse.Namespace(dir=a.dir, name="v2", fresh=False, judges=False))
    print("=" * 72)
    return cmd_compare(argparse.Namespace(dir=a.dir, a="v1", b="v2"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("demo"); p.add_argument("dir"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("init"); p.add_argument("dir")
    p = sub.add_parser("run"); p.add_argument("dir"); p.add_argument("--name", default="v1")
    p.add_argument("--fresh", action="store_true", help="call the app again instead of reusing saved outputs")
    p.add_argument("--judges", action="store_true", help="also run judges.py (calls a model: costs money)")
    p = sub.add_parser("agree"); p.add_argument("dir"); p.add_argument("--name", default="v1")
    p.add_argument("--apply-to", help="another (unlabelled) run whose flagged rate to correct with these TPR/TNR")
    p = sub.add_parser("compare"); p.add_argument("dir"); p.add_argument("a"); p.add_argument("b")
    p = sub.add_parser("plan"); p.add_argument("--rate", type=float, default=0.05, help="how common the failure is")
    p.add_argument("--tpr", type=float, default=0.85, help="the TPR you expect"); p.add_argument("--half-width", type=float, default=0.05)
    a = ap.parse_args()
    return {"demo": cmd_demo, "init": cmd_init, "run": cmd_run, "agree": cmd_agree, "compare": cmd_compare, "plan": cmd_plan}[a.cmd](a)


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):  # UTF-8 output on every system, including Windows consoles
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
