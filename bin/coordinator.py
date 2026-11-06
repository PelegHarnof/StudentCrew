"""StudentCrew coordinator launcher; called by the platform shell entrypoints."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from student_crew.coordinator import main

raise SystemExit(main())
