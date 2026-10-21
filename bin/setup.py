"""Entry point for bin/setup and bin\\setup.ps1, which pick a Python >= 3.11 first."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from student_crew.setup import main  # noqa: E402

raise SystemExit(main())
