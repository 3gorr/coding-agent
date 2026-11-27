from pathlib import Path


def check(workspace):
    return (Path(workspace) / 'note.txt').read_text().strip() == 'alpha\nbeta'
