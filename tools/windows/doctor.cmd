@echo off
rem D3RPC doctor for Windows: runs tools\d3rpc.py doctor.
set "D3RPC_TOOL_NAME=%~nx0"
call "%~dp0d3rpc.cmd" doctor %*
