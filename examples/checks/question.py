"""The reply has to give the right amount and mention that shipping is free."""
import os
from pathlib import Path

reply = Path(os.environ["PAYBACK_REPLY"]).read_text("utf-8").lower()
assert "76" in reply
assert "shipping" in reply
