"""Regenerate tests/contract/openapi_paths.json. Run only after an intentional API change."""
import json
from pathlib import Path

from app.main import app

pairs = sorted([(m, p) for p, ops in app.openapi()["paths"].items() for m in ops if m in {"get", "post", "put", "patch", "delete"}])
Path(__file__).with_name("openapi_paths.json").write_text(json.dumps(pairs, indent=1))
print(len(pairs), "operations written")
