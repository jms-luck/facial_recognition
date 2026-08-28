"""Shared setup for the Steps 43-45 demo scenarios. Adds IBVAP/ to sys.path
so these scripts can be run directly (`python demo/demo_authorized_person.py`)
without installing the backend package.
"""
import os
import sys

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if IBVAP_ROOT not in sys.path:
    sys.path.insert(0, IBVAP_ROOT)

TEST_ASSETS = os.path.join(IBVAP_ROOT, "ai", "test_assets")


def banner(title: str):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)
