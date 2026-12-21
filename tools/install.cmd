@echo off
setlocal
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS%" set "PS=powershell.exe"
set "SCRIPT=%~dp0install.ps1"
set "TMPSCRIPT="
if exist "%SCRIPT%" (
    findstr /C:"d3rpc-installer" "%SCRIPT%" >nul 2>nul
    if not errorlevel 1 goto run
)
set "TMPSCRIPT=%TEMP%\d3rpc-install-%RANDOM%-%RANDOM%.ps1"
set "PS1URL=https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.ps1"
if defined D3RPC_INSTALL_PS1_URL set "PS1URL=%D3RPC_INSTALL_PS1_URL%"
echo Downloading D3RPC installer...
"%PS%" -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -TimeoutSec 60 -Uri $env:PS1URL -OutFile $env:TMPSCRIPT"
if errorlevel 1 (
    if defined TMPSCRIPT if exist "%TMPSCRIPT%" del /q "%TMPSCRIPT%" >nul 2>nul
    echo install.cmd: download failed. Check your internet connection, or download tools\install.ps1 and run it directly. 1>&2
    exit /b 1
)
set "SCRIPT=%TMPSCRIPT%"
:run
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" %*
set "CODE=%ERRORLEVEL%"
if defined TMPSCRIPT if exist "%TMPSCRIPT%" del /q "%TMPSCRIPT%" >nul 2>nul
exit /b %CODE%
