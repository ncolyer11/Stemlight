#!/bin/bash

# ./build.sh          the normal app
# ./build.sh --gpu    the Research Edition, which can also search on an NVIDIA GPU
GPU=0
if [ "$1" = "--gpu" ]; then
    GPU=1
elif [ -n "$1" ]; then
    echo "Usage: ./build.sh [--gpu]"
    exit 1
fi

# Built with the project's Poetry environment, which uses the system Python and its Tk (conda's Tk
# draws bitmap fonts). STEMLIGHT_PYTHON picks another one.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PYTHON="${STEMLIGHT_PYTHON:-}"
if [ -z "$PYTHON" ]; then
    # without any active environment, which Poetry would otherwise use instead of its own
    ENV_PATH="$(env -u CONDA_PREFIX -u CONDA_DEFAULT_ENV -u VIRTUAL_ENV poetry env info --path 2>/dev/null)"
    PYTHON="$ENV_PATH/bin/python"
fi
if [ ! -x "$PYTHON" ] || ! "$PYTHON" -c "import PyInstaller" 2>/dev/null; then
    echo "Can't find a Poetry environment with PyInstaller. Run:"
    echo "    poetry install    (or: poetry run pip install pyinstaller)"
    exit 1
fi
"$PYTHON" packaging/check_linux_fonts.py || exit 1

# The optional native kernel (src/model/native, C99, no dependencies). If it can't be built the app is built without it
# and falls back to its NumPy code, so this never stops the release build
NATIVE=()
if "$PYTHON" -m src.model.native.build; then
    NATIVE=(--add-binary "$PWD/src/model/native/stemlight_kernel.so:src/model/native")
else
    echo "WARNING: building WITHOUT the native kernel (slower searches); see the message above."
fi

if [ "$GPU" -eq 1 ]; then
    # Never installs anything itself
    if ! "$PYTHON" -c "import cupy, nvidia.cuda_nvrtc, nvidia.cuda_runtime"; then
        echo "The GPU build needs CuPy. Run:"
        echo "    poetry run pip install -r packaging/requirements-gpu.txt"
        exit 1
    fi
    NAME="Stemlight Research GPU for Linux"
    ZIP="Stemlight_Research_GPU_for_Linux.zip"
    EXTRA=(
        --runtime-hook "$PWD/packaging/gpu_runtime_hook.py"
        --collect-all cupy
        --collect-all cupy_backends
        --collect-all cuda.pathfinder
        --collect-data nvidia.cuda_runtime
        --hidden-import nvidia.cuda_runtime
        --hidden-import nvidia.cuda_nvrtc
        --hidden-import graphlib
    )
    echo "Building the research (GPU) version: about 700 MB unpacked and 300 MB zipped."
else
    NAME="Stemlight for Linux"
    ZIP="Stemlight_for_Linux.zip"
    # Keep CuPy out even if this environment has it
    EXTRA=(
        --exclude-module cupy
        --exclude-module cupyx
        --exclude-module cupy_backends
        --exclude-module cuda.pathfinder
        --exclude-module nvidia
    )
fi

# Run PyInstaller
# the .spec file goes in build/, not the repo root, so the paths it reads are absolute
"$PYTHON" -m PyInstaller \
--noconfirm \
--specpath build \
--add-data "$PWD/src/assets:src/assets" \
--icon="$PWD/src/assets/icon.ico" \
--name "$NAME" \
--windowed \
--hidden-import PIL._tkinter_finder \
--collect-submodules src.i18n.locales \
"${NATIVE[@]}" \
"${EXTRA[@]}" \
stemlight.py

# Check if PyInstaller was successful
if [ $? -ne 0 ]; then
    echo "PyInstaller build failed. Exiting."
    exit 1
fi

# Compress the output directory
cd dist || exit 1
zip -FSr "$ZIP" "$NAME"  # -FS: drop files a previous build left in the zip

# Check if compression was successful
if [ $? -ne 0 ]; then
    echo "Compression failed. Exiting."
    exit 1
fi

echo "Build and compression completed successfully."
