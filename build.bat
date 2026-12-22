@echo off

:: build.bat        the normal app
:: build.bat gpu    the research version, which can also search on an NVIDIA GPU
set "GPU="
if /I "%~1"=="gpu" (
    set "GPU=1"
) else if not "%~1"=="" (
    echo Usage: build.bat [gpu]
    exit /b 1
)

:: Check if conda is available
where conda >nul 2>&1
if %errorlevel% neq 0 (
    echo "Conda is not installed or not in the PATH. Please install Conda and try again."
    exit /b 1
)

:: Activate the Anaconda environment
CALL conda activate stemlight

:: Check if the environment activation was successful
if %errorlevel% neq 0 (
    echo "Failed to activate the Conda environment 'stemlight'. Please ensure it exists and try again."
    exit /b 1
)

:: The optional native kernel (src\model\native, C99, no dependencies). If it can't be built (no gcc) the app is built
:: without it and falls back to its NumPy code, so this never stops the release build
set "NATIVE="
python -m src.model.native.build
if %errorlevel% neq 0 (
    echo WARNING: building WITHOUT the native kernel ^(slower searches^); see the message above.
) else (
    set "NATIVE=--add-binary "%CD%\src\model\native\stemlight_kernel.dll;src/model/native""
)

:: Keep CuPy out of the normal build even if this environment has it
set "NAME=Stemlight for Windows"
set "EXTRA=--exclude-module cupy --exclude-module cupyx --exclude-module cupy_backends --exclude-module cuda.pathfinder --exclude-module nvidia"

:: The research version instead. The check never installs anything itself
if defined GPU (
    python -c "import cupy, nvidia.cuda_nvrtc, nvidia.cuda_runtime"
    if errorlevel 1 (
        echo The GPU build needs CuPy. In the 'stemlight' environment run:
        echo     pip install -r packaging/requirements-gpu.txt
        exit /b 1
    )
    set "NAME=Stemlight Research GPU for Windows"
    set "EXTRA=--runtime-hook "%CD%\packaging\gpu_runtime_hook.py" --collect-all cupy --collect-all cupy_backends --collect-all cuda.pathfinder --collect-data nvidia.cuda_runtime --hidden-import nvidia.cuda_runtime --hidden-import nvidia.cuda_nvrtc --hidden-import graphlib"
    echo Building the research GPU version: expect about 700 MB unpacked and 300 MB zipped.
)

:: Build with PyInstaller
:: the .spec file goes in build\, not the repo root, so the paths it reads are absolute
python -m PyInstaller ^
--noconfirm ^
--specpath build ^
--add-data "%CD%\src\assets;src/assets" ^
--icon="%CD%\src\assets\icon.ico" ^
--name "%NAME%" ^
--windowed ^
--collect-submodules src.i18n.locales ^
%NATIVE% ^
%EXTRA% ^
stemlight.py

:: Check if PyInstaller was successful
if %errorlevel% neq 0 (
    echo "PyInstaller build failed. Exiting."
    exit /b 1
)

:: Compress the output folder
powershell Compress-Archive -Path 'dist\\%NAME%\\*' -Force -DestinationPath '%NAME%.zip'

:: Check if compression was successful
if %errorlevel% neq 0 (
    echo "Compression failed. Exiting."
    exit /b 1
)

echo "Build and compression completed successfully."