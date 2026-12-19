@echo off
set "D3RPC_TOOL_NAME=%~nx0"
call "%~dp0d3rpc.cmd" find-data %*
