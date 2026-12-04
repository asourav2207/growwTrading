"""Codex-only header helper. Never run this manually or log its output."""
import json
from pathlib import Path
print(json.dumps({'Authorization':'Bearer '+(Path.home()/'.codex/groww/private.token').read_text().strip()}))
