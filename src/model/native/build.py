"""Build the optional native kernel for this machine: ``python -m src.model.native.build``.

Needs a C compiler (gcc, clang or cc; MinGW gcc on Windows). Prints a warning and exits 1 if it can't build, which
the release scripts treat as "ship without it" (the app then uses its NumPy code). Never run by the app itself.
Options: ``--out PATH`` (default: next to the sources), ``--cc COMPILER`` (or env ``CC``), ``--sanitize``
(address + undefined behaviour sanitizers, Linux dev builds only).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "stemlight_kernel.c")
NAMES = {"win32": "stemlight_kernel.dll", "darwin": "stemlight_kernel.dylib"}
LIBRARY_NAME = NAMES.get(sys.platform, "stemlight_kernel.so")
# portable baseline: no -march=native, no -ffast-math, no fused multiply-add (results must match NumPy to ~1e-15)
FLAGS = ["-O3", "-std=c99", "-mtune=generic", "-ffp-contract=off", "-fno-math-errno", "-fvisibility=hidden",
         "-Wall", "-Wextra", "-shared"]


def find_compiler(requested=None):
    for name in (requested, os.environ.get("CC"), "gcc", "cc", "clang"):
        if name and shutil.which(name):
            return shutil.which(name)
    if sys.platform == "win32":
        for path in (r"C:\MinGW\bin\gcc.exe", r"C:\msys64\ucrt64\bin\gcc.exe", r"C:\msys64\mingw64\bin\gcc.exe"):
            if os.path.isfile(path):
                return path
    return None


def build(out=None, cc=None, sanitize=False, verbose=True):
    """Compile the kernel. Returns the library path, or None (with the reason printed) on failure."""
    compiler = find_compiler(cc)
    if compiler is None:
        print("WARNING: no C compiler found; the optional native kernel is not built (the app will use NumPy).")
        return None
    out = out or os.path.join(HERE, LIBRARY_NAME)
    cmd = [compiler, *FLAGS]
    if sys.platform == "win32":
        cmd += ["-static-libgcc"]  # no libgcc DLL beside the app
    else:
        cmd += ["-fPIC", "-pthread"]
    if sanitize:
        cmd += ["-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-fno-sanitize-recover=undefined"]
    # compile in a scratch folder first so a failed build never leaves a broken library behind
    with tempfile.TemporaryDirectory() as scratch:
        built = os.path.join(scratch, os.path.basename(out))
        cmd += ["-o", built, SOURCE]
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"WARNING: could not run the C compiler ({exc}); the optional native kernel is not built.")
            return None
        if done.returncode != 0:
            print("WARNING: the native kernel did not compile; the app will use NumPy.\n" + done.stderr[-2000:])
            return None
        shutil.move(built, out)
    if verbose:
        print(f"built {out} with {os.path.basename(compiler)}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--cc")
    ap.add_argument("--sanitize", action="store_true")
    args = ap.parse_args(argv)
    return 0 if build(args.out, args.cc, args.sanitize) else 1


if __name__ == "__main__":
    sys.exit(main())
