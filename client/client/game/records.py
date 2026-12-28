"""Small JSON records kept per character under ~/.revenant.

records.read(path)         # the dict, or None: missing, unreadable or no dict
records.write(path, data)  # its directory made when missing
records.remove(path)       # a missing one is fine
"""

import json


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write(path, data, **options):
    """`options` go to json.dumps (indent, sort_keys)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, **options), encoding="utf-8")


def remove(path):
    try:
        path.unlink()
    except OSError:
        pass
