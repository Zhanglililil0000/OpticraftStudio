@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "OPTICRAFT_ENTRY=main.py"
@"%~dp0app\launch.cmd" %*
