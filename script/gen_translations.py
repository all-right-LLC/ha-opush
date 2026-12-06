"""Generate translations/en.json from strings.json, resolving [%key:…%] references.

Custom integrations don't get Home Assistant's translation build, so the
references must be resolved before shipping. Run with the dev venv:

    .venv/bin/python script/gen_translations.py
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import homeassistant

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION = ROOT / "custom_components" / "opush"
REF = re.compile(r"\[%key:([^%]+)%\]")


def _lookup(tree: dict[str, Any], path: str) -> Any:
    node: Any = tree
    for part in path.split("::"):
        node = node[part]
    return node


def main() -> None:
    strings = json.loads((INTEGRATION / "strings.json").read_text())
    common = json.loads(
        (Path(homeassistant.__file__).parent / "strings.json").read_text()
    )
    roots = {"common": common["common"], "component": {"opush": strings}}

    def resolve(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: resolve(v) for k, v in value.items()}
        if isinstance(value, str):
            return REF.sub(lambda m: resolve(_lookup(roots, m.group(1))), value)
        return value

    out = resolve(strings)
    (INTEGRATION / "translations" / "en.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
