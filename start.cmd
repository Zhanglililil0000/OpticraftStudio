@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "OPTICRAFT_PYTHON=D:\Anaconda\envs\py313\python.exe"
if not exist "%OPTICRAFT_PYTHON%" (
    echo [OpticraftStudio] Python was not found at "%OPTICRAFT_PYTHON%". 1>&2
    pause
    exit /b 1
)

pushd "%~dp0" || exit /b 1
if not exist "app\main.py" (
    echo [OpticraftStudio] app\main.py is missing. Keep start.cmd in the project folder. 1>&2
    popd
    pause
    exit /b 1
)

"%OPTICRAFT_PYTHON%" "app\main.py" %*
set "OPTICRAFT_EXIT_CODE=%ERRORLEVEL%"
popd

if not "%OPTICRAFT_EXIT_CODE%"=="0" (
    echo [OpticraftStudio] Startup exited with code %OPTICRAFT_EXIT_CODE%. 1>&2
    pause
)
exit /b %OPTICRAFT_EXIT_CODE%
