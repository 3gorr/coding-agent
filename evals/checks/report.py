import json
from pathlib import Path


def check(workspace):
    value = json.loads((Path(workspace) / 'report.json').read_text())
    return value == {'total': 3, 'open_count': 2, 'closed_count': 1, 'open_ids': ['T1', 'T3']}
