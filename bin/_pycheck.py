# Launcher probe: print this interpreter's path if it can run StudentCrew
# (Python >= 3.11), otherwise exit 1. Kept syntax-compatible with old Pythons.
import sys

if sys.version_info >= (3, 11):
    print(sys.executable)
else:
    sys.exit(1)
