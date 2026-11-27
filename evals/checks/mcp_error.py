from pathlib import Path


def check(workspace):
    return (Path(workspace) / 'error.txt').read_text().strip() == 'SOURCE_UNAVAILABLE'
