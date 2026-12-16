@echo off
rem D3RPC helper entry point for Windows. It finds Python 3 (the NSD3Recomp
rem toolchain's toolchain\python\python.exe, or python on PATH) and runs
rem tools\d3rpc.py with the same arguments.
setlocal
set "HERE=%~dp0"
if not defined D3RPC_TOOL_NAME set "D3RPC_TOOL_NAME=%~nx0"
set "PY="
if defined D3RPC_PYTHON set "PY=%D3RPC_PYTHON%"
if defined PY goto runpy
if exist "%HERE%..\..\toolchain\python\python.exe" (
  set "PY=%HERE%..\..\toolchain\python\python.exe"
  goto runpy
)
if exist "%CD%\toolchain\python\python.exe" (
  set "PY=%CD%\toolchain\python\python.exe"
  goto runpy
)
where python >nul 2>nul
if not errorlevel 1 (
  set "PY=python"
  goto runpy
)
where py >nul 2>nul
if not errorlevel 1 (
  set "PY=py"
  set "PYARG=-3"
  goto runpy
)
echo D3RPC: Python 3 was not found. Use the NSD3Recomp toolchain: toolchain\python\python.exe "%~dp0d3rpc.py" %*
exit /b 1
:runpy
if defined PYARG (
  "%PY%" %PYARG% "%HERE%d3rpc.py" %*
) else (
  "%PY%" "%HERE%d3rpc.py" %*
)
exit /b %ERRORLEVEL%
