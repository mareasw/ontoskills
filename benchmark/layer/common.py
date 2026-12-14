"""Loaders shared by the layer experiments.

Only what has to agree across experiments lives here: which questions a half
means and which gold-fact items it keeps. Each experiment still loads its own
files and prints its own tables — its logic is the record of the measurement and
is left where it is.
"""

from __future__ import annotations

import json
from pathlib import Path


def items_for(layer: Path, half: str = "all") -> list[dict]:
    """The gold-fact questions of ``layer``, restricted to ``half`` when given."""
    selection = json.loads((layer / "corpus/selection.json").read_text(encoding="utf-8"))
    wanted: set[str] | None = None
    if half != "all":
        split = json.loads((layer / "runs/split.json").read_text(encoding="utf-8"))
        wanted = set(split[half])
    return [
        item
        for item in selection["items"]
        if (wanted is None or item["qid"] in wanted) and item.get("gold_facts")
    ]
