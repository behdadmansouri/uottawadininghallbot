import sys
from pathlib import Path

# Make the project root importable regardless of where pytest is invoked from.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURE_HTML = ROOT / "file_to_be_scraped.txt"
