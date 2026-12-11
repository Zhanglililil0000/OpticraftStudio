@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "OPTICRAFT_PYTHON=D:\Anaconda\envs\py313\python.exe"
if not exist "%OPTICRAFT_PYTHON%" (
    echo [DLC Editor] Python was not found at "%OPTICRAFT_PYTHON%". 1>&2
    pause
    exit /b 1
)

pushd "%~dp0" || exit /b 1
"%OPTICRAFT_PYTHON%" "app\dlc_editor.py" %*
set "OPTICRAFT_EXIT_CODE=%ERRORLEVEL%"
popd

if not "%OPTICRAFT_EXIT_CODE%"=="0" (
    echo [DLC Editor] Startup exited with code %OPTICRAFT_EXIT_CODE%. 1>&2
    pause
)
exit /b %OPTICRAFT_EXIT_CODE%
