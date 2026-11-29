#!/usr/bin/env python3
"""Run the Python demo integration suite with no third-party packages."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), pattern="test_web_demo.py")
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
