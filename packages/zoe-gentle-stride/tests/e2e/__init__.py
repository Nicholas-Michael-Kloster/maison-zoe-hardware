"""Opaque-box 4-tier E2E test suite for zoe-gentle-stride.

Pure Python stdlib at import time; third-party inspection libraries
(Playwright, python-pptx, Pillow) are loaded lazily only for Tiers 3-4
and visual/browser self-tests.
"""

import sys

sys.dont_write_bytecode = True

__all__ = ["SUITE_NAME"]

SUITE_NAME = "zoe-gentle-stride-e2e"
