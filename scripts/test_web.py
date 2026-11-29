#!/usr/bin/env python3
"""Run black-box Python tests against the compiled C HTTP server."""
import os,sys,unittest
root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,root)
suite=unittest.defaultTestLoader.discover(os.path.join(root,"tests"),pattern="test_c_web.py")
r=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if r.wasSuccessful() else 1)
