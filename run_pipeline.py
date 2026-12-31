"""Run the whole pipeline (or part of it) with one command.

    .venv\\Scripts\\python.exe run_pipeline.py                 # all five stages in order
    .venv\\Scripts\\python.exe run_pipeline.py --stages 1 2    # only stages 1 and 2
    .venv\\Scripts\\python.exe run_pipeline.py --skip-unimplemented

A stage that is still a placeholder raises NotImplementedError. By default the
runner stops there and says which member owns it; with --skip-unimplemented it
reports the stage as skipped and carries on.
"""
from __future__ import annotations

import argparse
import importlib
import sys
import time

STAGES = [
    (1, "src.data_acquisition", "Data acquisition, validation and cleaning", "Betty Oda"),
    (2, "src.eda", "Exploratory data analysis", "Bethlehem Derbie"),
    (3, "src.features", "Features, preprocessing and split", "Amanuel Merara"),
    (4, "src.models", "Baseline and intermediate models", "Siham Kassim"),
    (5, "src.evaluate_deploy", "Tuning, final evaluation and deployment", "Biruh Alemayehu"),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stages", type=int, nargs="+", choices=[s[0] for s in STAGES],
                        help="stage numbers to run (default: all, in order)")
    parser.add_argument("--skip-unimplemented", action="store_true",
                        help="skip placeholder stages instead of stopping")
    args = parser.parse_args(argv)

    wanted = set(args.stages) if args.stages else {s[0] for s in STAGES}
    results = []
    for number, module_name, title, owner in STAGES:
        if number not in wanted:
            continue
        print(f"\n=== Stage {number}: {title} ({owner}) ===", flush=True)
        started = time.time()
        try:
            importlib.import_module(module_name).main()
        except NotImplementedError as exc:
            print(f"[NOT IMPLEMENTED] {exc}")
            results.append((number, "not implemented", 0.0))
            if not args.skip_unimplemented:
                print("Stopping. Use --skip-unimplemented to continue past placeholder stages.")
                _summary(results)
                return 2
            continue
        results.append((number, "done", time.time() - started))

    _summary(results)
    return 0


def _summary(results: list[tuple[int, str, float]]) -> None:
    print("\nSummary")
    for number, status, seconds in results:
        print(f"  stage {number}: {status}" + (f" ({seconds:.1f}s)" if status == "done" else ""))


if __name__ == "__main__":
    sys.exit(main())
