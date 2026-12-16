@echo off
rem D3RPC settings for Windows: runs tools\d3rpc.py settings.
set "D3RPC_TOOL_NAME=%~nx0"
call "%~dp0d3rpc.cmd" settings %*
