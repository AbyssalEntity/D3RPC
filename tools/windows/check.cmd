@echo off
rem D3RPC check for Windows: runs tools\d3rpc.py check.
set "D3RPC_TOOL_NAME=%~nx0"
call "%~dp0d3rpc.cmd" check %*
