"""Read Terraform files as plain Python data, so that tests can check what a configuration says."""

import collections
import pathlib

import hcl2

ROOT = pathlib.Path(__file__).resolve().parents[1]

Terraform = collections.namedtuple("Terraform", "resources data variables modules")


def _plain(value):
    # python-hcl2 keeps the quotes around literal strings. Expressions stay as "${...}" text.
    if isinstance(value, str):
        return value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {_plain(key): _plain(item) for key, item in value.items() if key not in ("__is_block__", "__comments__")}
    return value


def _by_type(blocks):
    named = {}
    for entry in blocks:
        for block_type, bodies in entry.items():
            named.setdefault(block_type, {}).update(bodies)
    return named


def _by_name(blocks):
    named = {}
    for entry in blocks:
        named.update(entry)
    return named


def terraform(path):
    """Parse one file under the repository root. `resources[type][name]` is a block body."""
    parsed = _plain(hcl2.loads((ROOT / path).read_text()))
    return Terraform(
        _by_type(parsed.get("resource", [])),
        _by_type(parsed.get("data", [])),
        _by_name(parsed.get("variable", [])),
        _by_name(parsed.get("module", [])),
    )
