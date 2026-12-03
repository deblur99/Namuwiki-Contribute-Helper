"""Load design JSON (paint) and data JSON (collections) via import."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .ast import CallExpr, CallStmt, Document
from .errors import NwikiError
from .paint import norm_hex

# Stem aliases that merge into DesignSystem
_DESIGN_STEMS = frozenset({"design-system", "designSystem", "DesignSystem"})

# Max nesting for non-DesignSystem JSON (albumList shape)
# Album JSON with trackInfo → tracks → track object → field needs 4;
# keep a little headroom for similar shapes.
_COLLECTION_MAX_DEPTH = 5

# Namespace value: string, HexColor CallExpr, list, or dict
DataValue = str | CallExpr | list | dict


def is_json_import_arg(arg: object) -> bool:
    return isinstance(arg, str) and arg.lower().endswith(".json")


def is_nwiki_import_arg(arg: object) -> bool:
    return isinstance(arg, str) and arg.lower().endswith(".nwiki")


_ASSET_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")


def is_asset_import_arg(arg: object) -> bool:
    if not isinstance(arg, str):
        return False
    lower = arg.lower()
    return any(lower.endswith(suf) for suf in _ASSET_SUFFIXES)


def is_design_system_ns(ns: str) -> bool:
    return ns in _DESIGN_STEMS or ns == "DesignSystem"


def resolve_json_path(path_arg: str, *, entry: Path) -> Path:
    """Resolve relative path against the .nwiki file directory; absolute as-is."""
    p = Path(path_arg)
    if p.is_absolute():
        return p
    base = entry.parent if entry.suffix else entry
    return (base / p).resolve()


def _hex_color_token(light: str, dark: str) -> CallExpr:
    return CallExpr(
        name="HexColor",
        args=[],
        kwargs={"light": light, "dark": dark},
    )


def normalize_design_entry(key: str, value: Any, *, path: Path) -> DataValue:
    """DesignSystem: string | {light, dark} → str | HexColor CallExpr."""
    if isinstance(value, str):
        if "," in value:
            raise NwikiError(
                f"JSON {key!r} in {path}: CSV dual colors removed; "
                'use {"light": "#…", "dark": "#…"}'
            )
        return value
    if isinstance(value, dict):
        keys = set(value.keys())
        if keys != {"light", "dark"}:
            raise NwikiError(
                f"JSON {key!r} in {path}: color object must have only "
                f'"light" and "dark" (got {sorted(keys)})'
            )
        light, dark = value["light"], value["dark"]
        if not isinstance(light, str) or not isinstance(dark, str):
            raise NwikiError(
                f"JSON {key!r} in {path}: light/dark must be strings"
            )
        norm_hex(light)
        norm_hex(dark)
        return _hex_color_token(light, dark)
    raise NwikiError(
        f"JSON value for {key!r} in {path} must be string or "
        f'{{"light","dark"}} (got {type(value).__name__})'
    )


def normalize_collection_entry(
    key: str, value: Any, *, path: Path, depth: int = 0
) -> DataValue:
    """Info/data JSON: string | string[] | object (depth ≤ 5)."""
    if depth > _COLLECTION_MAX_DEPTH:
        raise NwikiError(
            f"JSON {key!r} in {path}: nesting deeper than "
            f"{_COLLECTION_MAX_DEPTH} is not allowed"
        )
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        out: list = []
        for i, item in enumerate(value):
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, (list, dict)):
                out.append(
                    normalize_collection_entry(
                        f"{key}[{i}]", item, path=path, depth=depth + 1
                    )
                )
            else:
                raise NwikiError(
                    f"JSON {key!r}[{i}] in {path}: list items must be "
                    f"string, list, or object (got {type(item).__name__})"
                )
        return out
    if isinstance(value, dict):
        out_d: dict[str, DataValue] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise NwikiError(
                    f"JSON object key must be string in {path}: {k!r}"
                )
            out_d[k] = normalize_collection_entry(
                f"{key}.{k}", v, path=path, depth=depth + 1
            )
        return out_d
    raise NwikiError(
        f"JSON value for {key!r} in {path} must be string, list, or object "
        f"(got {type(value).__name__})"
    )


# Back-compat name used by older tests
def normalize_json_entry(key: str, value: Any, *, path: Path) -> DataValue:
    return normalize_design_entry(key, value, path=path)


def load_json_file(path: Path, *, design: bool) -> dict[str, DataValue]:
    if not path.is_file():
        raise NwikiError(f"cannot load import({str(path)!r}): file not found")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise NwikiError(f"cannot parse JSON {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise NwikiError(f"JSON root must be an object: {path}")
    out: dict[str, DataValue] = {}
    for k, v in raw.items():
        if not isinstance(k, str):
            raise NwikiError(f"JSON key must be string in {path}: {k!r}")
        if design:
            out[k] = normalize_design_entry(k, v, path=path)
        else:
            out[k] = normalize_collection_entry(k, v, path=path)
    return out


def load_design_json(path: Path) -> dict[str, DataValue]:
    return load_json_file(path, design=True)


def load_data_json(path: Path) -> dict[str, DataValue]:
    return load_json_file(path, design=False)


# Back-compat alias
def load_flat_string_json(path: Path) -> dict[str, DataValue]:
    return load_design_json(path)


def import_binding(stmt: CallStmt) -> str | None:
    """Explicit `as` from `import Name from`, else None."""
    raw = stmt.kwargs.get("as")
    return raw if isinstance(raw, str) and raw else None


def component_import_names(doc: Document) -> dict[str, CallStmt]:
    """
    Tag name → import stmt for components.
    - import Name from \"….nwiki\" → Name
    - import(Name) / import(\"Name\") → Name (legacy search)
    """
    names: dict[str, CallStmt] = {}
    for s in doc.stmts:
        if s.name != "import" or not s.args:
            continue
        arg = s.args[0]
        if is_json_import_arg(arg) or is_asset_import_arg(arg):
            continue
        binding = import_binding(s)
        if binding:
            if is_nwiki_import_arg(arg) or isinstance(arg, str):
                names[binding] = s
            continue
        if is_nwiki_import_arg(arg):
            assert isinstance(arg, str)
            names[Path(arg).stem] = s
            continue
        if isinstance(arg, str):
            names[arg] = s
    return names


def resolve_asset_imports(doc: Document) -> Document:
    """
    import Logo from \"….png\" → doc.asset_bindings[Logo] = basename.
    Requires the file to exist on disk. Drops those import stmts.
    """
    entry = Path(doc.path) if doc.path else Path(".")
    bindings: dict[str, str] = dict(doc.asset_bindings)
    kept: list[CallStmt] = []

    for s in doc.stmts:
        if s.name == "import" and s.args and is_asset_import_arg(s.args[0]):
            path_arg = s.args[0]
            assert isinstance(path_arg, str)
            resolved = resolve_json_path(path_arg, entry=entry)
            if not resolved.is_file():
                raise NwikiError(
                    f"cannot load image import {path_arg!r}: file not found "
                    f"(resolved {resolved})"
                )
            name = import_binding(s) or resolved.stem
            if name in bindings:
                raise NwikiError(f"duplicate asset import {name!r}")
            bindings[name] = resolved.name
            continue
        kept.append(s)

    doc.stmts = kept
    doc.asset_bindings = bindings
    return doc


def resolve_json_imports(doc: Document) -> Document:
    """
    Load JSON imports into doc.data_namespaces.
    DesignSystem stems → paint schema; other bindings → collection schema.
    """
    entry = Path(doc.path) if doc.path else Path(".")
    namespaces: dict[str, dict[str, DataValue]] = {}
    kept_stmts: list[CallStmt] = []

    for s in doc.stmts:
        if s.name == "import" and s.args and is_json_import_arg(s.args[0]):
            path_arg = s.args[0]
            assert isinstance(path_arg, str)
            resolved = resolve_json_path(path_arg, entry=entry)
            ns = import_binding(s) or resolved.stem
            if ns in namespaces:
                raise NwikiError(f"duplicate JSON import namespace {ns!r}")
            design = is_design_system_ns(ns) or is_design_system_ns(
                resolved.stem
            )
            namespaces[ns] = load_json_file(resolved, design=design)
            continue
        kept_stmts.append(s)

    doc.stmts = kept_stmts
    doc.data_namespaces = namespaces
    merge_design_system(doc)
    return doc


def merge_design_system(doc: Document) -> None:
    """Normalize DesignSystem stem aliases to one map (keys come from JSON only)."""
    namespaces = doc.data_namespaces

    ds: dict[str, DataValue] = {}
    found = False
    for key in list(namespaces.keys()):
        if key in _DESIGN_STEMS or key == "DesignSystem":
            ds.update(namespaces[key])
            found = True

    if not found:
        return

    namespaces["DesignSystem"] = dict(ds)
    for alias in ("design-system", "designSystem"):
        if alias in namespaces or found:
            namespaces[alias] = dict(ds)
