#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point do Atticus no Windows.

Define caminhos sob %LOCALAPPDATA%/Atticus e delega para atticus.py.
Funciona no Windows sem dependências de macOS (launchctl, Info.plist, fcntl).
"""

import os
import sys

os.environ['ATTICUS_PLATFORM'] = 'windows'

# Garante que a pasta do script esteja no path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atticus  # noqa: E402

if __name__ == '__main__':
    atticus.main()
