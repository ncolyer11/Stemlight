#!/bin/bash

# ./build.sh          the normal app
# ./build.sh --gpu    the research version, which can also search on an NVIDIA GPU
GPU=0
if [ "$1" = "--gpu" ]; then
    GPU=1
elif [ -n "$1" ]; then
    echo "Usage: ./build.sh [--gpu]"
    exit 1
fi

# Check if conda is available
if ! command -v conda &> /dev/null; then
    echo "Conda is not installed or not in the PATH. Please install Conda and try again."
    exit 1
fi

# Activate the conda environment
eval "$(conda shell.bash hook)"
conda activate stemlight

# Check if the environment activation was successful
if [ $? -ne 0 ]; then
    echo "Failed to activate the Conda environment 'stemlight'. Please ensure it exists and try again."
    exit 1
fi

# Optional: extract version if needed
# version=$(python3 -c "from src.assets.version import version; print(version)")

if [ "$GPU" -eq 1 ]; then
    # Never installs anything itself
    if ! python -c "import cupy, nvidia.cuda_nvrtc, nvidia.cuda_runtime"; then
        echo "The GPU build needs CuPy. In the 'stemlight' environment run:"
        echo "    pip install -r packaging/requirements-gpu.txt"
        exit 1
    fi
    NAME="Stemlight Research GPU for Linux"
    ZIP="Stemlight_Research_GPU_for_Linux.zip"
    EXTRA=(
        --runtime-hook packaging/gpu_runtime_hook.py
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
pyinstaller \
--noconfirm \
--add-data "src/assets:src/assets" \
--icon="src/assets/icon.ico" \
--name "$NAME" \
--windowed \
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
