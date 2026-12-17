"""Lambda handler scaffolds.

Day 1 contains pure handler functions using the storage interface so they can
be tested locally. Day 4 wraps them in thin AWS Lambda entrypoints.
"""

from .generate_plan import generate_plan
from .upload import parse_and_store_upload

__all__ = ["generate_plan", "parse_and_store_upload"]
