"""PyInstaller runtime hook of the research (GPU) build only: runs before the app does.

In a frozen app ``cuda.pathfinder`` can't search site-packages, and its last resort is to run
``sys.executable -m <probe module>``. That is the app itself, which would start again and again.
So answer such a probe here, and point CuPy at the bundled CUDA files so it isn't needed.
Nothing here may stop the app: without a usable GPU it carries on with the CPU.
"""
import os
import sys

_PROBE = "cuda.pathfinder._dynamic_libs.dynamic_lib_subprocess"

# This has to come before anything that could fail
if sys.argv[1:3] == ["-m", _PROBE]:
    try:
        import runpy

        sys.argv = [sys.argv[0], *sys.argv[3:]]
        runpy.run_module(_PROBE, run_name="__main__")
    except Exception:
        sys.exit(1)
    sys.exit(0)


def _set_up_cuda():
    os.environ.setdefault("STEMLIGHT_RESEARCH", "1")
    os.environ["STEMLIGHT_CUDA_HOOK"] = "1"  # without this the app won't import CuPy when frozen

    nvidia = os.path.join(sys._MEIPASS, "nvidia")
    # the bundled headers, not those of whatever CUDA toolkit this computer has
    runtime = os.path.join(nvidia, "cuda_runtime")
    if os.path.isdir(runtime):
        os.environ["CUDA_PATH"] = runtime
        os.environ.pop("CUDA_HOME", None)

    # The optimiser's worker processes only use the CPU, so spare them the 100 MB compiler
    if any(a == "--multiprocessing-fork" or a.startswith("from multiprocessing") for a in sys.argv[1:]):
        return

    # Load NVRTC up front: pathfinder then finds it already loaded instead of searching
    import ctypes
    import glob

    for pattern in ("cuda_nvrtc/lib/libnvrtc.so.*", "cuda_nvrtc/bin/nvrtc64_*.dll"):
        for library in sorted(glob.glob(os.path.join(nvidia, *pattern.split("/")))):
            if ".alt." in os.path.basename(library):
                continue
            try:
                if os.name == "nt":
                    folder = os.path.dirname(library)
                    os.add_dll_directory(folder)
                    # NVRTC loads its builtins DLL by name, which looks along PATH
                    os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
                ctypes.CDLL(library, mode=getattr(os, "RTLD_GLOBAL", 0))
            except OSError:
                pass  # no usable GPU stack


try:
    _set_up_cuda()
except Exception:
    pass
