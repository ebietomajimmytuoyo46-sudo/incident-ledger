import json

import pytest
import yaml

RECORD = {
    "title": "Checkout failed",
    "service": "checkout",
    "severity": 2,
    "started": "2026-03-02T10:00:00Z",
    "detected": "2026-03-02T10:10:00Z",
    "mitigated": "2026-03-02T10:40:00Z",
    "resolved": "2026-03-02T12:00:00Z",
    "impact": "Some orders failed.",
    "cause": "defect",
    "explanation": "A connection pool was never released.",
    "actions": [
        {"description": "Add a test", "purpose": "prevent", "owner": "ana", "due": "2026-04-01"}
    ],
}


@pytest.fixture
def write(tmp_path):
    """Create an incident folder. Pass None to leave a field out."""

    def make(name="inc", files=None, **changes):
        folder = tmp_path / name
        folder.mkdir()
        record = {k: v for k, v in (RECORD | changes).items() if v is not None}
        # Written as plain YAML, so that times and dates go through the real parser.
        text = yaml.safe_dump(record, sort_keys=False).replace("'", "")
        (folder / "incident.yaml").write_text(text, encoding="utf-8")
        for file, content in (files or {}).items():
            text = content if isinstance(content, str) else json.dumps(content)
            (folder / file).write_text(text, encoding="utf-8")
        return folder

    return make
