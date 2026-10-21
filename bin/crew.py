"""StudentCrew CLI entry point. Run it through bin/crew (macOS/Linux/WSL) or
bin\\crew.cmd (Windows), which pick a Python >= 3.11 first."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from student_crew.crew import main  # noqa: E402

raise SystemExit(main())
