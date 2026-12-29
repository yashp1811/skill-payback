"""Start payback without installing it. Used by the plugin's skills."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from payback.cli import main

raise SystemExit(main())
