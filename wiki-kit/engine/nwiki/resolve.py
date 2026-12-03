"""Resolve import() / import from and merge props / JSON data into template trees."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from .ast import (
    CallExpr,
    CallStmt,
    Document,
    Element,
    EnumRef,
    InterpPart,
    InterpString,
    MemberAccess,
    PropDecl,
)
from .data_load import (
    component_import_names,
    is_nwiki_import_arg,
    resolve_asset_imports,
    resolve_json_imports,
    resolve_json_path,
)
from .errors import NwikiError
from .parser import parse_file


def default_search_dirs(entry: Path) -> list[Path]:
    dirs: list[Path] = [entry.parent]
    sibling_components = entry.parent / "components"
    if sibling_components.is_dir():
        dirs.append(sibling_components)
    parent_components = entry.parent.parent / "components"
    if parent_components.is_dir() and parent_components not in dirs:
        dirs.append(parent_components)

    root = entry.resolve()
    for p in root.parents:
        if (p / "examples").is_dir():
            dirs.append(p / "examples")
            break
        if (p / "components").is_dir() and (p / "components") not in dirs:
            dirs.append(p / "components")
            break
    seen: set[Path] = set()
    out: list[Path] = []
    for d in dirs:
        rp = d.resolve()
        if rp not in seen:
            seen.add(rp)
            out.append(d)
    return out


def resolve_imports(
    doc: Document,
    *,
    search_dirs: list[Path] | None = None,
    data_namespaces: dict | None = None,
    asset_bindings: dict[str, str] | None = None,
) -> Document:
    """Expand imported components + <Name .../> into inlined template elements."""
    entry = Path(doc.path) if doc.path else Path(".")
    dirs = search_dirs or default_search_dirs(entry)
    namespaces = (
        data_namespaces
        if data_namespaces is not None
        else dict(doc.data_namespaces)
    )
    assets = (
        asset_bindings
        if asset_bindings is not None
        else dict(doc.asset_bindings)
    )

    out = Document(
        path=doc.path,
        stmts=[s for s in doc.stmts if s.name != "import"],
        template=[],
        data_namespaces=dict(namespaces),
        asset_bindings=dict(assets),
        document_name=doc.document_name,
        prop_decls=dict(doc.prop_decls),
        stub_data=dict(doc.stub_data),
    )

    imports = component_import_names(doc)
    loaded: dict[str, Document] = {}

    def load_component(name: str, stmt: CallStmt) -> Document:
        if name in loaded:
            return loaded[name]
        arg = stmt.args[0] if stmt.args else None
        if isinstance(arg, str) and is_nwiki_import_arg(arg):
            path = resolve_json_path(arg, entry=entry)
            if not path.is_file():
                raise NwikiError(
                    f"cannot resolve import {name} from {arg!r} "
                    f"(resolved {path}; relative to {entry.parent})"
                )
            comp = parse_file(str(path))
            comp = resolve_asset_imports(comp)
            loaded[name] = resolve_json_imports(comp)
            return loaded[name]
        for d in dirs:
            candidate = d / f"{name}.nwiki"
            if candidate.is_file():
                comp = parse_file(str(candidate))
                comp = resolve_asset_imports(comp)
                loaded[name] = resolve_json_imports(comp)
                return loaded[name]
        raise NwikiError(f"cannot resolve import({name})")

    for name, stmt in imports.items():
        load_component(name, stmt)

    out.template = [deepcopy(el) for el in doc.template]

    # Page-level namespaces + seed declared props (standalone component file).
    # Prefer stub { } test data; bare map/list seeds are empty (field walks error).
    stub = out.stub_data
    for key in stub:
        if key not in out.prop_decls:
            raise NwikiError(
                f"unknown stub key {key!r} (not in props {{ }})"
            )
    page_props: dict[str, Any] = {}
    for name, decl in out.prop_decls.items():
        if name in stub:
            page_props[name] = stub[name]
        elif decl.kind == "list":
            page_props[name] = []
        elif decl.kind == "map":
            page_props[name] = {}
        else:
            page_props[name] = ""
    out.template = _resolve_nodes(
        out.template,
        page_props,
        namespaces,
        assets,
        {},
        components=loaded,
    )

    return out


def _bind_name(val, *, what: str = "key/value/item") -> str:
    """key=section / value=albums / item=title → binding identifier."""
    if isinstance(val, EnumRef):
        return val.name
    if isinstance(val, str) and val.isidentifier():
        return val
    if isinstance(val, MemberAccess) and len(val.parts) == 1:
        return val.parts[0]
    raise NwikiError(
        f"ForEach {what}= must be a bare identifier "
        f"(got {type(val).__name__})"
    )


def _expand_foreach(
    el: Element,
    props: dict[str, Any],
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any],
    components: dict[str, Document],
) -> list[Element]:
    if "in" not in el.attrs or el.attrs["in"] is None:
        raise NwikiError("ForEach requires in=", index=el.tag_start)

    has_item = el.attrs.get("item") is not None
    has_key = el.attrs.get("key") is not None
    has_value = el.attrs.get("value") is not None

    coll = _subst_value(
        el.attrs["in"], props, data_namespaces, asset_bindings, locals_
    )
    in_idx = el.attr_starts.get("in", el.tag_start)

    if has_item:
        if has_key or has_value:
            raise NwikiError(
                "ForEach item= cannot be combined with key= or value=",
                index=el.tag_start,
            )
        if not isinstance(coll, list):
            raise NwikiError(
                "ForEach item= requires in= to be a list "
                f"(got {type(coll).__name__})",
                index=in_idx,
            )
        item_name = _bind_name(el.attrs["item"], what="item")
        out: list[Element] = []
        for v in coll:
            scope = {**locals_, item_name: v}
            body = deepcopy(el.children)
            out.extend(
                _resolve_nodes(
                    body,
                    props,
                    data_namespaces,
                    asset_bindings,
                    scope,
                    components=components,
                )
            )
        return out

    if not has_key or not has_value:
        raise NwikiError(
            "ForEach requires key= and value= (or use item= for lists)",
            index=el.tag_start,
        )
    key_name = _bind_name(el.attrs["key"], what="key")
    value_name = _bind_name(el.attrs["value"], what="value")
    if isinstance(coll, dict):
        pairs = list(coll.items())
    elif isinstance(coll, list):
        pairs = [(str(i), v) for i, v in enumerate(coll)]
    else:
        raise NwikiError(
            "ForEach in= must be a list or object "
            f"(got {type(coll).__name__})",
            index=in_idx,
        )

    out = []
    for k, v in pairs:
        scope = {**locals_, key_name: k, value_name: v}
        body = deepcopy(el.children)
        out.extend(
            _resolve_nodes(
                body,
                props,
                data_namespaces,
                asset_bindings,
                scope,
                components=components,
            )
        )
    return out


def _expand_component_call(
    el: Element,
    comp: Document,
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any],
    components: dict[str, Document],
) -> list[Element]:
    """Inline an imported component call (top-level or inside ForEach)."""
    site = el.tag_start
    try:
        props = _bind_component_props(
            comp.prop_decls, el, data_namespaces, asset_bindings, locals_
        )
    except NwikiError as e:
        raise _remap_to_call_site(e, el) from e
    merged_ns = {**data_namespaces, **comp.data_namespaces}
    merged_assets = {**asset_bindings, **comp.asset_bindings}
    tree = deepcopy(comp.template)
    if site is not None:
        _stamp_diag_site(tree, site)
    return _resolve_nodes(
        tree,
        props,
        merged_ns,
        merged_assets,
        {},
        components=components,
    )


def _resolve_nodes(
    nodes: list[Element],
    props: dict[str, Any],
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any],
    *,
    components: dict[str, Document] | None = None,
) -> list[Element]:
    components = components or {}
    result: list[Element] = []
    for el in nodes:
        if el.name == "ForEach":
            result.extend(
                _expand_foreach(
                    el,
                    props,
                    data_namespaces,
                    asset_bindings,
                    locals_,
                    components,
                )
            )
            continue
        if el.name in components:
            result.extend(
                _expand_component_call(
                    el,
                    components[el.name],
                    data_namespaces,
                    asset_bindings,
                    locals_,
                    components,
                )
            )
            continue
        for k, v in list(el.attrs.items()):
            el.attrs[k] = _subst_value(
                v, props, data_namespaces, asset_bindings, locals_
            )
        el.children = _resolve_nodes(
            el.children,
            props,
            data_namespaces,
            asset_bindings,
            locals_,
            components=components,
        )
        result.append(el)
    return result


def _bind_component_props(
    decls: dict[str, PropDecl],
    el: Element,
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any],
) -> dict[str, Any]:
    """Map call-site attrs to props; resolve collections without stringifying."""
    props: dict[str, Any] = {}
    for k, v in el.attrs.items():
        props[k] = _attr_to_prop_value(
            v, {}, data_namespaces, asset_bindings, locals_
        )

    if not decls:
        return props

    for k in props:
        if k not in decls:
            raise NwikiError(
                f"unknown prop {k!r} on <{el.name}> (not in props {{ }})",
                index=el.tag_start,
            )
    for name, decl in decls.items():
        if not decl.optional and name not in props:
            raise NwikiError(
                f"missing required prop {name!r} on <{el.name}>",
                index=el.tag_start,
            )
        if name not in props:
            continue
        val = props[name]
        if decl.kind == "list" and not isinstance(val, list):
            raise NwikiError(
                f"prop {name!r} expected list, got {type(val).__name__}",
                index=el.tag_start,
            )
        if decl.kind == "map" and not isinstance(val, dict):
            raise NwikiError(
                f"prop {name!r} expected map, got {type(val).__name__}",
                index=el.tag_start,
            )
        if decl.kind == "string" and not isinstance(val, str):
            # Allow HexColor CallExpr → wiki string for paint props
            from .ast import CallExpr as CE
            from .paint import paint_to_wiki

            if isinstance(val, CE) and val.name == "HexColor":
                props[name] = paint_to_wiki(val)
            else:
                raise NwikiError(
                    f"prop {name!r} expected string, got {type(val).__name__}",
                    index=el.tag_start,
                )
    return props


def _attr_to_prop_value(
    val,
    props: dict[str, Any],
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any],
) -> Any:
    if isinstance(val, (MemberAccess, EnumRef)):
        return _subst_expr(
            val, props, data_namespaces, asset_bindings, locals_
        )
    if isinstance(val, InterpString):
        return _subst_value(
            val, props, data_namespaces, asset_bindings, locals_
        )
    if isinstance(val, str):
        return val
    if isinstance(val, CallExpr):
        return _subst_value(
            val, props, data_namespaces, asset_bindings, locals_
        )
    return val


def _bare_message(err: NwikiError) -> str:
    msg = err.args[0] if err.args else str(err)
    if isinstance(msg, str) and err.index is not None:
        suf = f" (at {err.index})"
        if msg.endswith(suf):
            return msg[: -len(suf)]
    return str(msg)


def _remap_to_call_site(err: NwikiError, el: Element) -> NwikiError:
    """Point component load/prop errors at the call-site tag in the parent file."""
    site = el.tag_start
    msg = f"<{el.name}>: {_bare_message(err)}"
    return NwikiError(msg, index=site)


def _stamp_diag_site(elements: list[Element], site: int) -> None:
    """Rewrite diagnostic indices onto the parent call site (component expand)."""
    for el in elements:
        el.tag_start = site
        if el.attr_starts:
            el.attr_starts = {k: site for k in el.attr_starts}
        else:
            el.attr_starts = {"_call": site}
        _stamp_diag_site(el.children, site)


def resolve_document(doc: Document) -> Document:
    """Asset + JSON imports then component imports + substitution."""
    doc = resolve_asset_imports(doc)
    doc = resolve_json_imports(doc)
    return resolve_imports(doc)


def _lookup_data_key(ns: dict, root: str, key: str):
    """Resolve DesignSystem.key / Info.key from JSON."""
    if key not in ns:
        raise NwikiError(f"unknown data key {root}.{key}")
    return ns[key]


def _walk_fields(cur: Any, keys: list[str], *, path: str) -> Any:
    """Descend one object field at a time (album.title, props.album.tracks)."""
    for key in keys:
        if not isinstance(cur, dict):
            raise NwikiError(
                f"cannot access .{key} on {type(cur).__name__} ({path})"
            )
        if key not in cur:
            raise NwikiError(f"unknown field {path}.{key}")
        cur = cur[key]
        path = f"{path}.{key}"
    return cur


def _subst_value(
    val,
    props: dict[str, Any],
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any] | None = None,
):
    locals_ = locals_ or {}
    if isinstance(val, InterpString):
        parts: list[InterpPart] = []
        for p in val.parts:
            if p.kind == "literal":
                parts.append(p)
            else:
                resolved = _subst_expr(
                    p.value, props, data_namespaces, asset_bindings, locals_
                )
                if isinstance(resolved, str):
                    parts.append(InterpPart(kind="literal", value=resolved))
                elif (
                    isinstance(resolved, CallExpr)
                    and resolved.name == "HexColor"
                ):
                    from .paint import paint_to_wiki

                    parts.append(
                        InterpPart(
                            kind="literal", value=paint_to_wiki(resolved)
                        )
                    )
                elif isinstance(resolved, (int, float)):
                    parts.append(
                        InterpPart(kind="literal", value=str(resolved))
                    )
                else:
                    parts.append(InterpPart(kind="expr", value=resolved))
        if parts and all(p.kind == "literal" for p in parts):
            return "".join(p.value for p in parts)
        return InterpString(parts=parts)
    if isinstance(val, (MemberAccess, EnumRef)):
        return _subst_expr(
            val, props, data_namespaces, asset_bindings, locals_
        )
    if isinstance(val, CallExpr):
        return CallExpr(
            name=val.name,
            args=[
                _subst_value(a, props, data_namespaces, asset_bindings, locals_)
                for a in val.args
            ],
            kwargs={
                k: _subst_value(
                    v, props, data_namespaces, asset_bindings, locals_
                )
                for k, v in val.kwargs.items()
            },
        )
    if isinstance(val, list):
        return [
            _subst_value(x, props, data_namespaces, asset_bindings, locals_)
            for x in val
        ]
    return val


def _subst_expr(
    expr,
    props: dict[str, Any],
    data_namespaces: dict,
    asset_bindings: dict[str, str],
    locals_: dict[str, Any] | None = None,
):
    locals_ = locals_ or {}
    # Loop locals / bare names / whole JSON ns: albums, section, Albums
    if isinstance(expr, EnumRef):
        if expr.name in locals_:
            return locals_[expr.name]
        if expr.name in asset_bindings:
            return asset_bindings[expr.name]
        if expr.name in data_namespaces:
            return data_namespaces[expr.name]
        return expr
    if isinstance(expr, MemberAccess):
        parts = expr.parts
        if len(parts) == 1:
            name = parts[0]
            if name in locals_:
                return locals_[name]
            if name in asset_bindings:
                return asset_bindings[name]
            if name in data_namespaces:
                return data_namespaces[name]
            return expr

        root = parts[0]
        # HexColor.white / .transparent — leave for paint
        if root == "HexColor":
            return expr

        if root == "props":
            if len(parts) < 2:
                raise NwikiError("props requires a field (props.name)")
            key = parts[1]
            if key not in props:
                raise NwikiError(f"unknown prop {key!r}")
            return _walk_fields(
                props[key], parts[2:], path=f"props.{key}"
            )

        if root in locals_:
            return _walk_fields(
                locals_[root], parts[1:], path=root
            )

        if root in data_namespaces:
            if len(parts) < 2:
                raise NwikiError(
                    f"data namespace {root!r} requires a key "
                    f"({root}.field)"
                )
            head = _lookup_data_key(
                data_namespaces[root], root, parts[1]
            )
            return _walk_fields(
                head, parts[2:], path=f"{root}.{parts[1]}"
            )

        raise NwikiError(
            f"unknown data namespace {root!r} "
            f'(import {root} from "….json" or use DesignSystem.*)'
        )
    if isinstance(expr, InterpString):
        return _subst_value(
            expr, props, data_namespaces, asset_bindings, locals_
        )
    if isinstance(expr, CallExpr):
        return _subst_value(
            expr, props, data_namespaces, asset_bindings, locals_
        )
    return expr
