"""Curated Gold relation and column allowlist, independent of BI dependencies."""
import json
import re
from dataclasses import dataclass
from pathlib import Path


IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,127}\Z")
REGISTRY = Path(__file__).with_name("gold-models.json")


@dataclass(frozen=True)
class Model:
    name: str
    alias: str
    kind: str
    required: bool
    key: str
    columns: tuple[str, ...]


def load_models(path: Path = REGISTRY) -> dict[str, Model]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema_version") != 1 or document.get("database") != "gold":
        raise ValueError("Only the reviewed Gold registry is supported")
    models = {}
    aliases = set()
    for name, value in document["models"].items():
        columns = tuple(value["columns"])
        if (not all(isinstance(v, str) and IDENTIFIER.fullmatch(v) for v in (name, value["alias"], value["key"], *columns))
                or not value["alias"].startswith("gold_") or value["alias"] in aliases
                or value["kind"] not in ("fact", "dimension", "kpi") or type(value["required"]) is not bool
                or not 1 <= len(columns) <= 32 or len(set(columns)) != len(columns) or value["key"] not in columns):
            raise ValueError("Invalid Gold model, column or grain definition")
        aliases.add(value["alias"])
        models[name] = Model(name, value["alias"], value["kind"], value["required"], value["key"], columns)
    if not models:
        raise ValueError("At least one reviewed model is required")
    return models
