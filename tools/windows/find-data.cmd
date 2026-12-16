@echo off
rem D3RPC find-data for Windows: runs tools\d3rpc.py find-data.
set "D3RPC_TOOL_NAME=%~nx0"
call "%~dp0d3rpc.cmd" find-data %*
