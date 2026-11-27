from pathlib import Path


def check(workspace):
    return (Path(workspace) / 'uppercase.txt').read_text().strip() == 'ALPHA\nBETA'
