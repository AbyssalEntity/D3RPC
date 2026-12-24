// Headless server control (D3_HEADLESS_HOST): reads "stop" lines from stdin so the
// game that started the server can stop it cleanly, and closes the router's ports on
// every exit. See host-changes-plan.txt section 3.
#pragma once

// Starts the stdin thread and registers the quit handler. Call once, after the log
// redirect and before the game starts.
void D3ServerControlStart();
