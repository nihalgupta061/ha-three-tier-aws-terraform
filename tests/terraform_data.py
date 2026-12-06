"""Read Terraform files as plain Python data, so that tests can check what a configuration says."""

import collections
import pathlib

import hcl2

ROOT = pathlib.Path(__file__).resolve().parents[1]

Terraform = collections.namedtuple("Terraform", "resources data variables modules outputs")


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


def terraform(path="."):
    """Parse every .tf file in a directory under the repository root, as Terraform itself does.

    `resources[type][name]` and `data[type][name]` are block bodies; `modules`, `variables` and `outputs` are
    keyed by name. Reading the whole directory means a block cannot hide in a file the tests do not open.
    """
    files = sorted((ROOT / path).glob("*.tf"))
    parsed = [_plain(hcl2.loads(file.read_text())) for file in files]

    def blocks(kind):
        return [entry for one in parsed for entry in one.get(kind, [])]

    return Terraform(
        _by_type(blocks("resource")),
        _by_type(blocks("data")),
        _by_name(blocks("variable")),
        _by_name(blocks("module")),
        _by_name(blocks("output")),
    )
