#!/usr/bin/env python3
"""The file a host starts. It runs the board.

  python3 bot.py

A host looks for bot.py or main.py, so this file makes the usual start command
work with no setting. Everything else is in board.py.
"""
import sys

import board

if __name__ == "__main__":
    sys.exit(board.main())
