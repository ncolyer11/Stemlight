"""Build the crimson layout catalogue for several platform sizes, then write the summary files.

    python tools/run_catalogue_batch.py                      (all default platforms)
    python tools/run_catalogue_batch.py 3x7 4x6 --max-disps 12

For each LxW this runs tools/exhaustive_catalogue.py twice: exact search (every position set in
every firing order) up to --exact-max dispensers (default 7), then the position scan with the first-k order
search up to --max-disps, refining the best layouts by trying every order of the first --refine-first (7)
dispensers (capped at the number of cells). Results land in docs/catalogue/."""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ["3x7", "4x7", "2x6", "3x6", "4x6", "2x5", "3x5", "4x5"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("platforms", nargs="*", default=DEFAULT, help="e.g. 3x7 4x6")
    ap.add_argument("--max-disps", type=int, default=12)
    ap.add_argument("--exact-max", type=int, default=7)
    ap.add_argument("--recheck", action="store_true",
                    help="also rerun the search pass for dispenser counts the exact pass covered")
    ap.add_argument("--refine-first", type=int, default=7)
    ap.add_argument("--refine-top", type=int, default=10)
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[],
                    help="anything after --extra goes to exhaustive_catalogue.py")
    args = ap.parse_args()
    script = str(ROOT / "tools" / "exhaustive_catalogue.py")
    for name in args.platforms:
        length, width = (int(x) for x in name.lower().split("x"))
        cells = length * width
        top_m = min(args.max_disps, cells)
        start = time.perf_counter()
        print(f"=== {length}x{width} ({cells} cells) ===", flush=True)
        exact_top = min(args.exact_max, cells)
        stages = [("exact pass", [sys.executable, script, str(length), str(width), "--exact",
                                  "--max-disps", str(exact_top)])]
        first = 1 if args.recheck else exact_top + 1
        if first <= top_m:
            stages.append((f"search pass (dispensers {first} to {top_m})",
                           [sys.executable, script, str(length), str(width),
                            "--min-disps", str(first), "--max-disps", str(top_m),
                            "--refine-first", str(args.refine_first),
                            "--refine-top", str(args.refine_top), *args.extra]))
        for label, cmd in stages:
            print(f"--- {length}x{width}: {label} ---", flush=True)
            subprocess.run(cmd, check=True, cwd=ROOT)
        print(f"=== {length}x{width} done in {(time.perf_counter() - start) / 60:.1f} min ===",
              flush=True)
    subprocess.run([sys.executable, str(ROOT / "tools" / "catalogue_summary.py")], check=True,
                   cwd=ROOT)


if __name__ == "__main__":
    main()
