import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import cast

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from app.types import TomlTable, TomlValue

BARE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
ENABLED_KEY = "enabled"
KIND_KEY = "kind"

# ---- Reading And Writing -------------------------------------------------------------------


def load_raw_config(config_path: Path) -> dict[str, TomlValue]:
    if not config_path.exists():
        return {}

    with config_path.open("rb") as f:
        return cast(dict[str, TomlValue], tomllib.load(f))


def save_raw_config(config_path: Path, data: TomlTable) -> None:
    content = dumps_toml(data)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(content, encoding="utf-8")


def dumps_toml(data: TomlTable) -> str:
    lines: list[str] = []
    _write_table(lines, [], data)
    return "\n".join(lines).strip("\n") + "\n"


def _write_table(lines: list[str], path: list[str], table: TomlTable) -> None:
    sub_tables: list[tuple[str, TomlTable]] = []
    table_arrays: list[tuple[str, list[TomlTable]]] = []
    for key, value in table.items():
        if isinstance(value, dict):
            sub_tables.append((key, value))
        elif not path and _is_table_array(value):
            table_arrays.append((key, cast(list[TomlTable], value)))
        else:
            lines.append(f"{format_toml_key(key)} = {format_toml_value(value)}")

    for key, sub_table in sub_tables:
        sub_path = [*path, key]
        lines.extend(["", f"[{'.'.join(format_toml_key(part) for part in sub_path)}]"])
        _write_table(lines, sub_path, sub_table)

    for key, items in table_arrays:
        for item in items:
            lines.extend(["", f"[[{format_toml_key(key)}]]"])
            for item_key, item_value in item.items():
                lines.append(f"{format_toml_key(item_key)} = {format_toml_value(item_value)}")


def _is_table_array(value: TomlValue) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)


def format_toml_key(key: str) -> str:
    if BARE_KEY_RE.match(key):
        return key
    return json.dumps(key, ensure_ascii=False)


def format_toml_value(value: TomlValue) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(format_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):  # pyright: ignore [reportUnnecessaryIsInstance]
        if not value:
            return "{}"
        items = (f"{format_toml_key(k)} = {format_toml_value(v)}" for k, v in value.items())
        return "{ " + ", ".join(items) + " }"
    raise TypeError(f"Unsupported TOML value: {value!r}")


def parse_toml_value(text: str) -> TomlValue:
    try:
        return cast(TomlValue, tomllib.loads(f"value = {text}")["value"])
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Not a valid TOML value: {text}") from exc


def parse_setting_value(text: str, previous: TomlValue | None = None) -> TomlValue:
    """Strings stay as typed; other settings are read as TOML literals, e.g. 2 or ["a"]."""
    if isinstance(previous, str):
        return text
    if previous is None:
        try:
            return parse_toml_value(text)
        except ValueError:
            return text
    return parse_toml_value(text)


def format_setting_value(value: TomlValue) -> str:
    if isinstance(value, str):
        return value
    return format_toml_value(value)


# ---- Providers -----------------------------------------------------------------------------


def get_providers(data: dict[str, TomlValue]) -> dict[str, dict[str, TomlValue]]:
    providers = data.setdefault("providers", {})
    if not isinstance(providers, dict):
        raise ValueError("[providers] must be a TOML table")
    return cast(dict[str, dict[str, TomlValue]], providers)


def get_entries(data: dict[str, TomlValue]) -> list[dict[str, TomlValue]]:
    entries = data.setdefault("entries", [])
    if not isinstance(entries, list):
        raise ValueError("[[entries]] must be declared as an array of tables")
    return cast(list[dict[str, TomlValue]], entries)


def is_provider_enabled(provider_config: Mapping[str, object]) -> bool:
    return provider_config.get(ENABLED_KEY, True) is not False


def add_provider(data: dict[str, TomlValue], name: str, kind: str) -> None:
    if not BARE_KEY_RE.match(name):
        raise ValueError("Provider names may only use letters, digits, '_' and '-'")
    providers = get_providers(data)
    if name in providers:
        raise ValueError(f"Provider '{name}' already exists")
    providers[name] = {KIND_KEY: kind, ENABLED_KEY: True}


def remove_provider(data: dict[str, TomlValue], name: str) -> None:
    get_providers(data).pop(name, None)
    entries = get_entries(data)
    entries[:] = [entry for entry in entries if entry.get("provider") != name]
