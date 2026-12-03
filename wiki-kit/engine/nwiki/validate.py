"""Structural validation for nwiki AST."""

from __future__ import annotations

from .ast import CallExpr, Document, Element, EnumRef, MemberAccess
from .docpath import needs_document_context, resolve_to_document
from .errors import NwikiError
from .paint import paint_to_wiki

# Attrs serialized via paint_to_wiki / _hex during render
_PAINT_ATTRS = frozenset(
    {
        "color",
        "bgColor",
        "borderColor",
        "colBgColor",
        "colColor",
        "dividerColor",
    }
)


def validate_document(doc: Document) -> None:
    for el in doc.template:
        _walk(el, parent=None, heading_depth=None, document_name=doc.document_name)
    for el in doc.template:
        _validate_paint_attrs(el)


def _bare_message(err: NwikiError) -> str:
    msg = err.args[0] if err.args else str(err)
    if isinstance(msg, str) and err.index is not None:
        suf = f" (at {err.index})"
        if msg.endswith(suf):
            return msg[: -len(suf)]
    return str(msg)


def _validate_paint_attrs(el: Element) -> None:
    for name, val in el.attrs.items():
        if name not in _PAINT_ATTRS or val is None:
            continue
        # DesignSystem tokens / HexColor / presets only
        if isinstance(val, (int, float, bool)):
            continue
        try:
            paint_to_wiki(val)
        except NwikiError as e:
            idx = el.attr_starts.get(name)
            if idx is None:
                idx = el.tag_start
            raise NwikiError(_bare_message(e), index=idx) from e
    for ch in el.children:
        _validate_paint_attrs(ch)


def _walk(
    el: Element,
    parent: Element | None,
    heading_depth: int | None,
    document_name: str | None,
) -> None:
    if el.name == "TableRow":
        if el.attrs.get("borderColor") is not None:
            raise NwikiError(
                "borderColor is Table-only (namuwiki tablebordercolor)"
            )
        if not el.children:
            raise NwikiError("TableRow must contain at least one TableColumn")
        for ch in el.children:
            if ch.name != "TableColumn":
                raise NwikiError(
                    f"TableRow direct child must be TableColumn, got {ch.name}"
                )
    if el.name == "TableColumn":
        if el.attrs.get("borderColor") is not None:
            raise NwikiError(
                "borderColor is Table-only (namuwiki tablebordercolor)"
            )
    if el.name == "Image":
        fn = el.attrs.get("fileName")
        src = el.attrs.get("src")
        if fn is not None and isinstance(fn, (EnumRef, MemberAccess)):
            label = (
                fn.name
                if isinstance(fn, EnumRef)
                else ".".join(fn.parts)
            )
            raise NwikiError(
                f"unknown image binding {label!r}; "
                'use import Name from "….png" then fileName=Name'
            )
        if fn is None and src is None:
            raise NwikiError("Image requires fileName or src")
        _validate_shadow_attr(el)
    if el.attrs.get("shadow") is not None and el.name not in ("Box", "Image"):
        raise NwikiError(
            "shadow is Box/Image-only (box-shadow)",
            index=el.attr_starts.get("shadow", el.tag_start),
        )
    if el.name == "Box":
        _validate_shadow_attr(el)
        for banned in (
            "color",
            "textAlign",
            "wordBreak",
            "fontSize",
            "fontFamily",
        ):
            if el.attrs.get(banned) is not None:
                raise NwikiError(
                    f"Box.{banned} is not allowed; set on Text/TitleText (or child) instead"
                )

        display = el.attrs.get("display")
        # Engine default display=.flex when omitted
        if display is None:
            is_flex = True
        else:
            name = (
                display.name
                if isinstance(display, EnumRef)
                else str(display).lstrip(".")
            )
            is_flex = name in ("flex", "inlineFlex")
        for flex_attr in (
            "alignItems",
            "justifyContent",
            "flexDirection",
            "gap",
        ):
            if el.attrs.get(flex_attr) is not None and not is_flex:
                raise NwikiError(
                    f"{flex_attr} requires display=.flex or .inlineFlex"
                )
    if el.name == "Grid":
        _validate_grid(el)
    if el.name == "Folding":
        title = el.attrs.get("title")
        if not isinstance(title, str) or not title:
            raise NwikiError("Folding requires title string")
    if el.name == "ForEach":
        raise NwikiError(
            "unresolved ForEach (engine should expand in/key/value before render)",
            index=el.tag_start,
        )
    if el.name == "List":
        if not el.children:
            raise NwikiError("List must contain at least one ListItem")
        for ch in el.children:
            if ch.name != "ListItem":
                raise NwikiError(
                    f"List direct child must be ListItem, got {ch.name}"
                )
    if el.name == "ListItem":
        if parent is None or parent.name != "List":
            raise NwikiError("ListItem must be a direct child of List")
    if el.name == "Link":
        _validate_link_targets(el, document_name)
    if el.name == "Heading":
        depth = 2 if heading_depth is None else heading_depth
        _validate_heading(el, depth=depth, document_name=document_name)
        for ch in el.children:
            if ch.name == "Heading":
                _walk(ch, el, heading_depth=depth + 1, document_name=document_name)
            else:
                _walk(ch, el, heading_depth=None, document_name=document_name)
        return
    for ch in el.children:
        _walk(ch, el, heading_depth=None, document_name=document_name)


def _check_to_document(path: str, document_name: str | None) -> None:
    if needs_document_context(path) and not document_name:
        raise NwikiError(
            'toDocument "./…" / "../…" requires document("…") at top level'
        )
    # Dry-run resolve (also catches ../ without parent)
    resolve_to_document(path, document_name)


def _grid_dim(val, attr: str) -> int:
    if isinstance(val, float) and val.is_integer():
        n = int(val)
    elif isinstance(val, int):
        n = val
    else:
        raise NwikiError(f"Grid.{attr} must be a positive integer")
    if n < 1:
        raise NwikiError(f"Grid.{attr} must be >= 1")
    return n


def _validate_grid(el: Element) -> None:
    cols = _grid_dim(el.attrs.get("columns"), "columns")
    rows = _grid_dim(el.attrs.get("rows"), "rows")
    gap = el.attrs.get("gap")
    if gap is not None and not isinstance(gap, (int, float)):
        if not (isinstance(gap, CallExpr) and gap.name == "LayoutLength"):
            raise NwikiError("Grid.gap expected number (px) or LayoutLength")
    cap = cols * rows
    n = len(el.children)
    if n > cap:
        raise NwikiError(
            f"Grid has {n} children but capacity is {cols}×{rows}={cap}"
        )


def _validate_shadow_attr(el: Element) -> None:
    val = el.attrs.get("shadow")
    if val is None:
        return
    idx = el.attr_starts.get("shadow", el.tag_start)
    if not isinstance(val, CallExpr) or val.name != "Shadow":
        raise NwikiError("shadow expected Shadow(...)", index=idx)
    if val.args:
        raise NwikiError(
            "Shadow uses labeled args only: x= y= blur= color=",
            index=idx,
        )
    allowed = frozenset({"x", "y", "blur", "color"})
    for key in val.kwargs:
        if key not in allowed:
            raise NwikiError(f"unknown Shadow arg {key!r}", index=idx)
    for name in ("x", "y", "blur"):
        n = val.kwargs.get(name)
        if n is None:
            continue
        if not isinstance(n, (int, float)):
            raise NwikiError(f"Shadow.{name} must be a number", index=idx)
    blur = val.kwargs.get("blur")
    if blur is not None and isinstance(blur, (int, float)) and float(blur) < 0:
        raise NwikiError("Shadow.blur must be >= 0", index=idx)


def _enum_attr_name(val) -> str:
    if isinstance(val, EnumRef):
        return val.name
    if isinstance(val, str):
        return val.lstrip(".")
    if isinstance(val, MemberAccess) and val.parts:
        return val.parts[-1]
    raise NwikiError(f"expected enum, got {type(val).__name__}")


def _validate_link_targets(el: Element, document_name: str | None) -> None:
    to_doc = el.attrs.get("toDocument")
    to_ext = el.attrs.get("toExternal")
    if to_doc is not None and to_ext is not None:
        raise NwikiError("Link cannot take both toDocument and toExternal")
    if to_doc is not None:
        if not isinstance(to_doc, str):
            raise NwikiError("Link toDocument must be string")
        _check_to_document(to_doc, document_name)
    if to_ext is not None and not isinstance(to_ext, str):
        raise NwikiError("Link toExternal must be string")
    weight = el.attrs.get("weight")
    if weight is not None:
        wname = _enum_attr_name(weight).lower()
        if wname not in ("bold", "regular"):
            raise NwikiError(
                f"Link weight expected .bold or .regular, got .{wname}"
            )


def _validate_heading(
    el: Element, *, depth: int, document_name: str | None
) -> None:
    if el.attrs.get("level") is not None:
        raise NwikiError(
            "Heading no longer takes level=…; nest <Heading> for deeper sections"
        )
    title = el.attrs.get("title")
    if not isinstance(title, str) or not title:
        raise NwikiError("Heading requires title string")
    if depth < 1 or depth > 6:
        raise NwikiError(
            f"Heading nesting exceeds max depth 6 (got {depth}); flatten sections"
        )
    to_doc = el.attrs.get("toDocument")
    to_ext = el.attrs.get("toExternal")
    if to_doc is not None and to_ext is not None:
        raise NwikiError("Heading cannot take both toDocument and toExternal")
    if to_doc is not None:
        if not isinstance(to_doc, str):
            raise NwikiError("Heading toDocument must be string")
        _check_to_document(to_doc, document_name)
    if to_ext is not None and not isinstance(to_ext, str):
        raise NwikiError("Heading toExternal must be string")
