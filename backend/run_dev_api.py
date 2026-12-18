"""Run the local ShaadiSense API with the backend virtual environment.

    .\\.venv\\Scripts\\python.exe run_dev_api.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from api.dev_server import main  # noqa: E402

if __name__ == "__main__":
    main()
