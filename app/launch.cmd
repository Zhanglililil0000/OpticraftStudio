@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1
if not defined OPTICRAFT_PYTHON if exist ".venv\Scripts\python.exe" set "OPTICRAFT_PYTHON=%CD%\.venv\Scripts\python.exe"
if not defined OPTICRAFT_PYTHON set "OPTICRAFT_PYTHON=D:\Anaconda\envs\py313\python.exe"
if not exist "%OPTICRAFT_PYTHON%" goto missing
"%OPTICRAFT_PYTHON%" "app\%OPTICRAFT_ENTRY%" %*
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" (
    echo [OpticraftStudio] Startup exited with code %result%. 1>&2
    pause
)
exit /b %result%

:missing
popd
echo [OpticraftStudio] Python not found at "%OPTICRAFT_PYTHON%". 1>&2
echo Create .venv as described in README.md or set OPTICRAFT_PYTHON to python.exe. 1>&2
pause
exit /b 1
