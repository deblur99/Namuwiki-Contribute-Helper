"""Render resolved nwiki AST to namuwiki raw markup."""

from __future__ import annotations

import re

from .ast import (
    CallExpr,
    CallStmt,
    Document,
    Element,
    EnumRef,
    InterpString,
    MemberAccess,
)
from .docpath import resolve_to_document
from .errors import NwikiError
from .frames import build_include_macro
from .paint import norm_hex as _norm_hex  # noqa: F401 — tests import _norm_hex

# Set for the duration of render_document (Link/Heading toDocument).
_render_document_name: str | None = None


def render_document(doc: Document) -> str:
    global _render_document_name
    parts: list[str] = []
    cats = [s for s in doc.stmts if s.name == "category"]
    incs = [s for s in doc.stmts if s.name in ("include", "includeFrame")]
    if cats:
        cat_bits: list[str] = []
        for s in cats:
            if not s.args or not isinstance(s.args[0], str):
                raise NwikiError("category() requires a string")
            cat_bits.append(f"[[분류:{s.args[0]}]]")
        parts.append("".join(cat_bits))
    for s in incs:
        parts.append(build_include_macro(s))
    prev = _render_document_name
    _render_document_name = doc.document_name
    try:
        emitted_toc = False
        for el in doc.template:
            if el.name == "Heading" and not emitted_toc:
                parts.append("[목차]\n[clearfix]")
                emitted_toc = True
                parts.append(render_heading(el, depth=2))
            else:
                parts.append(render_element(el, table_ctx=None))
        return "\n".join(p for p in parts if p is not None and p != "")
    finally:
        _render_document_name = prev


def render_element(el: Element, *, table_ctx: dict | None) -> str:
    name = el.name
    if name == "Table":
        return render_table(el)
    if name == "TableRow":
        raise NwikiError("TableRow outside Table")
    if name == "TableColumn":
        raise NwikiError("TableColumn outside TableRow")
    if name == "TitleText":
        return render_title_text(el)
    if name == "Text":
        return render_text(el)
    if name == "Image":
        return render_image(el)
    if name == "Link":
        return render_link(el)
    if name == "Comment":
        return render_comment(el)
    if name == "Space":
        return " "
    if name == "br":
        return "[br]"
    if name == "YouTube":
        return render_youtube(el)
    if name == "Box":
        return render_box(el)
    if name == "Grid":
        return render_grid(el)
    if name == "Folding":
        return render_folding(el)
    if name == "Heading":
        return render_heading(el, depth=2)
    if name == "Badge":
        return render_badge(el)
    if name == "Quote":
        return render_quote(el)
    if name == "List":
        return render_list(el, depth=1)
    if name == "ListItem":
        raise NwikiError("ListItem outside List")
    raise NwikiError(f"unknown element {name}")


def render_box(el: Element) -> str:
    style = _box_style_string(el)
    body = render_inline_children(
        el.children, delimiter=el.attrs.get("delimiter")
    )
    if style:
        return '{{{#!wiki style="' + style + '"\n' + body + "\n}}}"
    return "{{{#!wiki\n" + body + "\n}}}"


def render_grid(el: Element) -> str:
    """
    Row-major columns as inline-block boxes with explicit width %.

    namuwiki drops flex/grid/calc, so those cells shrink to content and sit
    on the left. `display: inline-block; width: ~1/N` is the supported way
    to take a fraction of the parent (same pattern as image max-width).

    Outer border is the wrapper. Inner lines are wrapper background
    (dividerColor) showing through cell margins (gap).
    align sets wrapper text-align, which places the inline-block row.
    """
    cols = _grid_dim(el.attrs.get("columns"), "columns")
    _grid_dim(el.attrs.get("rows"), "rows")

    width_attr = el.attrs.get("width")
    if width_attr is not None:
        width_css = _layout_length_css(width_attr)
    else:
        width_css = "100%"

    align = el.attrs.get("align")
    aname = _enum_name(align) if align is not None else "left"
    if aname not in ("left", "center", "right"):
        raise NwikiError(f"unknown Grid align .{aname}")

    wrap = [
        "display: block",
        f"width: {width_css}",
        "box-sizing: border-box",
        f"text-align: {aname}",
    ]
    if el.attrs.get("margin") is not None:
        for prop, value in _spacing_decls("margin", el.attrs["margin"]):
            wrap.append(f"{prop}: {value}")
    if el.attrs.get("padding") is not None:
        for prop, value in _spacing_decls("padding", el.attrs["padding"]):
            wrap.append(f"{prop}: {value}")
    if el.attrs.get("border") is not None:
        wrap.append(f"border: {_border_css(el.attrs['border'])}")
        if el.attrs.get("borderColor") is not None:
            wrap.append(
                f"border-color: {_paint_css(el.attrs['borderColor'], lower=True)}"
            )
    elif el.attrs.get("borderColor") is not None:
        wrap.append(
            f"border: 1px solid {_paint_css(el.attrs['borderColor'], lower=True)}"
        )
    if el.attrs.get("dividerColor") is not None:
        wrap.append(
            "background-color: "
            + _paint_css(el.attrs["dividerColor"], lower=True)
        )

    gap_attr = el.attrs.get("gap")
    cell_gap_css = None
    if gap_attr is not None:
        gap_css = _gap_css(gap_attr)
        if gap_css.endswith("px"):
            try:
                half = float(gap_css[:-2]) / 2
                half_s = str(int(half)) if half.is_integer() else str(half)
                cell_gap_css = f"{half_s}px"
            except ValueError:
                cell_gap_css = gap_css
        else:
            cell_gap_css = gap_css

    # Leave a little room for margins so N cells stay on one row.
    pct = max(1, int(100 / cols) - (2 if cell_gap_css else 1))
    cell = [
        "display: inline-block",
        f"width: {pct}%",
        "vertical-align: top",
        "box-sizing: border-box",
        # Content inside each column (image/text), not the column's place in the row.
        "text-align: center",
    ]
    # Narrow parents: min-width forces wrap (1–2 cols) without @media.
    if el.attrs.get("cellMinWidth") is not None:
        cell.append(
            f"min-width: {_layout_length_css(el.attrs['cellMinWidth'])}"
        )
    if cell_gap_css:
        cell.append(f"margin: {cell_gap_css}")
    if el.attrs.get("bgColor") is not None:
        cell.append(
            "background-color: "
            + _paint_css(el.attrs["bgColor"], lower=True)
        )
    cell_style = "; ".join(cell)

    pieces: list[str] = []
    for ch in el.children:
        inner = render_element(ch, table_ctx=None)
        pieces.append(
            '{{{#!wiki style="' + cell_style + '"\n' + inner + "\n}}}"
        )
    style = "; ".join(wrap)
    return '{{{#!wiki style="' + style + '"\n' + "".join(pieces) + "\n}}}"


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


_HEADING_BLOCK_NAMES = frozenset(
    {"Box", "Grid", "Folding", "Quote", "Table", "List", "Heading", "Badge"}
)


def _heading_child_is_block(el: Element) -> bool:
    return el.name in _HEADING_BLOCK_NAMES


def _nearest_non_br_heading_sibling(
    children: list[Element], idx: int, step: int
) -> Element | None:
    j = idx + step
    while 0 <= j < len(children):
        ch = children[j]
        if ch.name != "br":
            return ch
        j += step
    return None


def _br_separates_heading_blocks(children: list[Element], idx: int) -> bool:
    if children[idx].name != "br":
        return False
    prev = _nearest_non_br_heading_sibling(children, idx, -1)
    nxt = _nearest_non_br_heading_sibling(children, idx, 1)
    if prev is None or nxt is None:
        return False
    return _heading_child_is_block(prev) and _heading_child_is_block(nxt)


def _heading_link_label(title: str) -> str:
    """Pipe label for == [[doc|…]] == — section titles are bold; links stay regular weight."""
    return (
        '{{{#!wiki style="display: inline; font-weight: normal;"'
        f"\n{title}}}}}"
    )


def render_folding(el: Element) -> str:
    title = el.attrs.get("title")
    if not isinstance(title, str) or not title:
        raise NwikiError("Folding requires title string")
    body = _render_flow_children(el.children)
    return "{{{#!folding [ " + title + " ]\n" + body + "\n}}}"


def render_heading(el: Element, *, depth: int = 2) -> str:
    """Root Heading → == (depth 2); nested Heading children deepen by 1 (max 6)."""
    if el.attrs.get("level") is not None:
        raise NwikiError(
            "Heading no longer takes level=…; nest <Heading> for deeper sections"
        )
    title = el.attrs.get("title")
    if not isinstance(title, str) or not title:
        raise NwikiError("Heading requires title string")
    if not isinstance(depth, int) or depth < 1 or depth > 6:
        raise NwikiError(
            f"Heading nesting exceeds max depth 6 (got {depth}); flatten sections"
        )

    to_doc = el.attrs.get("toDocument")
    to_ext = el.attrs.get("toExternal")
    if to_doc is not None and to_ext is not None:
        raise NwikiError("Heading cannot take both toDocument and toExternal")
    if isinstance(to_doc, str):
        target = resolve_to_document(to_doc, _render_document_name)
        heading_text = f"[[{target}|{_heading_link_label(title)}]]"
    elif isinstance(to_ext, str):
        heading_text = f"[[{to_ext}|{_heading_link_label(title)}]]"
    elif to_doc is not None or to_ext is not None:
        raise NwikiError("Heading toDocument/toExternal must be string")
    else:
        heading_text = title

    collapsed = el.attrs.get("collapsed") is True
    marks = "=" * depth
    if collapsed:
        line = f"{marks}# {heading_text} #{marks}"
    else:
        line = f"{marks} {heading_text} {marks}"

    if not el.children:
        return line
    chunks: list[str] = [line]
    for i, ch in enumerate(el.children):
        if ch.name == "br" and _br_separates_heading_blocks(el.children, i):
            chunks.append("")
            continue
        if ch.name == "Heading":
            chunks.append(render_heading(ch, depth=depth + 1))
        else:
            chunks.append(render_element(ch, table_ctx=None))
    # Empty chunks = blank wiki line between block siblings (not [br]).
    return "\n".join(c for c in chunks if c is not None)


def render_quote(el: Element) -> str:
    """Namuwiki blockquote: each output line prefixed with '> '."""
    body = _render_flow_children(el.children)
    if not body:
        return "> "
    if "\n" in body:
        lines = body.split("\n")
        return "\n".join(f"> {line}" if line else ">" for line in lines)
    return f"> {body}"


def render_list(el: Element, *, depth: int = 1) -> str:
    """Unordered list: ` · 본문` (middle dot); nested List → one more leading space."""
    if depth < 1:
        raise NwikiError(f"List depth must be >= 1 (got {depth})")
    chunks: list[str] = []
    for ch in el.children:
        if ch.name != "ListItem":
            raise NwikiError(f"List direct child must be ListItem, got {ch.name}")
        chunks.append(render_list_item(ch, depth=depth))
    return "\n".join(c for c in chunks if c is not None and c != "")


def render_list_item(el: Element, *, depth: int) -> str:
    """One bullet line (and nested lists) for a ListItem."""
    prefix = (" " * depth) + "· "
    body_children: list[Element] = []
    nested: list[Element] = []
    for ch in el.children:
        if ch.name == "List":
            nested.append(ch)
        else:
            body_children.append(ch)
    body = _render_flow_children(body_children)
    # Only the first line gets ` · `. Later lines (e.g. {{{#!wiki …}}}) must not:
    # namuwiki treats every ` · ` line as a new list item.
    if not body:
        lines = [prefix.rstrip()]
    elif "\n" in body:
        first, *rest = body.split("\n")
        lines = [f"{prefix}{first}", *rest]
    else:
        lines = [f"{prefix}{body}"]
    for nest in nested:
        nested_out = render_list(nest, depth=depth + 1)
        if nested_out:
            lines.append(nested_out)
    return "\n".join(lines)


def render_badge(el: Element) -> str:
    """Sugar: inline-block padded chip Box."""
    attrs = dict(el.attrs)
    if "display" not in attrs:
        attrs["display"] = EnumRef(name="inlineBlock")
    if "padding" not in attrs:
        attrs["padding"] = CallExpr(
            name="Spacing",
            args=[],
            kwargs={"vertical": 4, "horizontal": 5},
        )
    if "borderRadius" not in attrs:
        attrs["borderRadius"] = 5
    if "color" not in attrs:
        attrs["color"] = CallExpr(name="HexColor", args=["#fff"], kwargs={})
    synthetic = Element(name="Box", attrs=attrs, children=el.children)
    return render_box(synthetic)


def _render_flow_children(children: list[Element]) -> str:
    parts: list[str] = []
    for ch in children:
        parts.append(render_element(ch, table_ctx=None))
    return "".join(parts)


def _box_style_string(el: Element) -> str:
    decls: list[str] = []

    def add(prop: str, value: str | None) -> None:
        if value is not None and value != "":
            decls.append(f"{prop}: {value}")

    # Defaults: display=.flex; when flex/inlineFlex, flexDirection=.column
    display = el.attrs.get("display")
    if display is None:
        display = EnumRef(name="flex")
    display_css = _display_css(display)
    add("display", display_css)

    for attr, css in (
        ("width", "width"),
        ("maxWidth", "max-width"),
        ("minWidth", "min-width"),
        ("height", "height"),
    ):
        if attr in el.attrs and el.attrs[attr] is not None:
            add(css, _layout_length_css(el.attrs[attr]))

    if el.attrs.get("margin") is not None:
        for prop, value in _spacing_decls("margin", el.attrs["margin"]):
            add(prop, value)
    if el.attrs.get("padding") is not None:
        for prop, value in _spacing_decls("padding", el.attrs["padding"]):
            add(prop, value)

    if el.attrs.get("border") is not None:
        add("border", _border_css(el.attrs["border"]))
    for attr, css in (
        ("borderTop", "border-top"),
        ("borderRight", "border-right"),
        ("borderBottom", "border-bottom"),
        ("borderLeft", "border-left"),
    ):
        if el.attrs.get(attr) is not None:
            add(css, _border_css(el.attrs[attr]))

    if el.attrs.get("borderRadius") is not None:
        add("border-radius", _radius_css(el.attrs["borderRadius"]))

    if el.attrs.get("shadow") is not None:
        add("box-shadow", _shadow_css(el.attrs["shadow"]))

    bg = el.attrs.get("bgColor")
    background = el.attrs.get("background")
    if background is not None and bg is not None:
        add("background-color", _paint_css(bg, lower=True))
        add("background", _background_css(background))
    elif background is not None:
        add("background", _background_css(background))
    elif bg is not None:
        add("background", _paint_css(bg, lower=True))

    if el.attrs.get("color") is not None:
        add("color", _paint_css(el.attrs["color"], lower=True))

    if el.attrs.get("opacity") is not None:
        add("opacity", _opacity_css(el.attrs["opacity"]))

    is_flex = display_css in ("flex", "inline-flex")
    if is_flex:
        flex_dir = el.attrs.get("flexDirection")
        if flex_dir is None:
            flex_dir = EnumRef(name="column")
        add("flex-direction", _flex_css(_enum_name(flex_dir)))
        if el.attrs.get("justifyContent") is not None:
            add(
                "justify-content",
                _flex_css(_enum_name(el.attrs["justifyContent"])),
            )
        if el.attrs.get("alignItems") is not None:
            cross = _enum_name(el.attrs["alignItems"])
            add("align-items", _flex_css(cross))
            # Column flex cross-axis is horizontal. text-align still works
            # when namuwiki drops align-items.
            if cross == "center":
                add("text-align", "center")
            elif cross in ("flexStart", "start"):
                add("text-align", "left")
            elif cross in ("flexEnd", "end"):
                add("text-align", "right")
        if el.attrs.get("gap") is not None:
            add("gap", _gap_css(el.attrs["gap"]))
    else:
        for flex_attr in ("alignItems", "justifyContent", "flexDirection", "gap"):
            if el.attrs.get(flex_attr) is not None:
                raise NwikiError(
                    f"{flex_attr} requires display=.flex or .inlineFlex"
                )

    # color kept for Badge sugar (synthetic Box); not a public Box attr
    extra = el.attrs.get("styleExtra")
    if isinstance(extra, str) and extra.strip():
        piece = extra.strip().rstrip(";")
        decls.append(piece)

    return "; ".join(decls)


def _display_css(val) -> str:
    name = _enum_name(val)
    mapping = {
        "block": "block",
        "inline": "inline",
        "inlineBlock": "inline-block",
        "inlineFlex": "inline-flex",
        "flex": "flex",
    }
    if name not in mapping:
        raise NwikiError(f"unknown BoxDisplay .{name}")
    return mapping[name]


def _gap_css(val) -> str:
    if isinstance(val, (int, float)):
        n = int(val) if isinstance(val, float) and val.is_integer() else val
        return f"{n}px"
    if isinstance(val, CallExpr) and val.name == "LayoutLength":
        return _layout_length_css(val)
    raise NwikiError("gap expected number (px) or LayoutLength")


def _flex_css(name: str) -> str:
    mapping = {
        "center": "center",
        "flexStart": "flex-start",
        "flexEnd": "flex-end",
        "stretch": "stretch",
        "baseline": "baseline",
        "spaceBetween": "space-between",
        "spaceAround": "space-around",
        "spaceEvenly": "space-evenly",
        "row": "row",
        "column": "column",
    }
    if name not in mapping:
        raise NwikiError(f"unknown flex value .{name}")
    return mapping[name]


def _line_height_css(val) -> str:
    if not isinstance(val, (int, float)):
        raise NwikiError(f"lineHeight must be a number (got {type(val).__name__})")
    if val <= 0:
        raise NwikiError("lineHeight must be greater than 0")
    return _num_str(val)


def _line_height_namu_style(val) -> str:
    """Namuwiki blocks raw line-height; use font shorthand workaround."""
    lh = _line_height_css(val)
    return (
        f"font: 1em/{lh}em math; font-family: revert; font-weight: inherit"
    )


def _word_break_css(name: str) -> str:
    mapping = {
        "keepAll": "keep-all",
        "breakAll": "break-all",
        "normal": "normal",
    }
    if name not in mapping:
        raise NwikiError(f"unknown WordBreak .{name}")
    return mapping[name]


def _layout_length_css(val) -> str:
    if isinstance(val, EnumRef) and val.name == "auto":
        return "auto"
    if isinstance(val, str) and val.lower() == "auto":
        return "auto"
    if isinstance(val, CallExpr) and val.name == "LayoutLength":
        if not val.args:
            raise NwikiError("LayoutLength requires length")
        n = val.args[0]
        if isinstance(n, EnumRef) and n.name == "auto":
            return "auto"
        if isinstance(n, str) and n.lower() == "auto":
            return "auto"
        n_s = _num_str(n)
        unit = EnumRef(name="point")
        if len(val.args) > 1:
            unit = val.args[1]
        elif "type" in val.kwargs:
            unit = val.kwargs["type"]
        uname = unit.name if isinstance(unit, EnumRef) else _enum_name(unit)
        if uname == "percent":
            return f"{n_s}%"
        if uname == "auto":
            return "auto"
        return f"{n_s}px"
    if isinstance(val, (int, float)):
        return f"{_num_str(val)}px"
    raise NwikiError("expected LayoutLength")


def _spacing_decls(css_prefix: str, val) -> list[tuple[str, str]]:
    """
    margin/padding CSS declarations.

    Partial sides (e.g. Spacing(top=4)) → longhands only (margin-top),
    so unspecified sides are not forced to 0.
    """
    if not isinstance(val, CallExpr) or val.name != "Spacing":
        return [(css_prefix, _spacing_side(val))]
    args, kw = val.args, val.kwargs
    if args and not kw:
        return [(css_prefix, _spacing_side(args[0]))]

    side_keys = ("top", "right", "bottom", "left")
    present_sides = [k for k in side_keys if k in kw]
    has_v = "vertical" in kw
    has_h = "horizontal" in kw

    # SPEC: top/bottom + horizontal → 2/3-value shorthand
    if present_sides and has_h and "right" not in kw and "left" not in kw:
        h = _spacing_side(kw["horizontal"])
        t = _spacing_side(kw["top"]) if "top" in kw else "0"
        if "bottom" in kw:
            b = _spacing_side(kw["bottom"])
            return [(css_prefix, f"{t} {h} {b}")]
        if "top" in kw:
            return [(css_prefix, f"{t} {h}")]
        # horizontal alone should not reach here (no present_sides)
        return [(css_prefix, f"{t} {h}")]

    if present_sides and not has_v and not has_h:
        if len(present_sides) == 4:
            t = _spacing_side(kw["top"])
            r = _spacing_side(kw["right"])
            b = _spacing_side(kw["bottom"])
            l = _spacing_side(kw["left"])
            return [(css_prefix, f"{t} {r} {b} {l}")]
        return [
            (f"{css_prefix}-{side}", _spacing_side(kw[side]))
            for side in side_keys
            if side in kw
        ]

    if has_v and has_h and not present_sides:
        v = _spacing_side(kw["vertical"])
        h = _spacing_side(kw["horizontal"])
        return [(css_prefix, f"{v} {h}")]

    if has_v and not has_h and not present_sides:
        v = _spacing_side(kw["vertical"])
        return [
            (f"{css_prefix}-top", v),
            (f"{css_prefix}-bottom", v),
        ]

    if has_h and not has_v and not present_sides:
        h = _spacing_side(kw["horizontal"])
        return [
            (f"{css_prefix}-left", h),
            (f"{css_prefix}-right", h),
        ]

    raise NwikiError(
        "Spacing: use all / vertical+horizontal / partial top|right|bottom|left "
        "(or top/bottom + horizontal)"
    )


def _spacing_side(val) -> str:
    if isinstance(val, EnumRef) and val.name == "auto":
        return "auto"
    if isinstance(val, str) and val.lower() == "auto":
        return "auto"
    if isinstance(val, (int, float)):
        return f"{_num_str(val)}px"
    raise NwikiError("Spacing side expected number or .auto")


def _border_css(val) -> str:
    if not isinstance(val, CallExpr) or val.name != "Border":
        raise NwikiError("expected Border(...)")
    width = val.kwargs.get("width", val.args[0] if val.args else 1)
    if isinstance(width, (int, float)) and float(width) == 0:
        return "none"
    w = f"{_num_str(width)}px"
    style_val = val.kwargs.get("style")
    if style_val is None and len(val.args) > 1:
        style_val = val.args[1]
    style = _enum_name(style_val) if style_val is not None else "solid"
    if style == "none":
        return "none"
    color_val = val.kwargs.get("color")
    if color_val is None and len(val.args) > 2:
        color_val = val.args[2]
    if color_val is not None:
        return f"{w} {style} {_paint_css(color_val, lower=True)}"
    return f"{w} {style}"


def _shadow_css(val) -> str:
    """Shadow(x= y= blur= color=?) → CSS box-shadow value (px)."""
    if not isinstance(val, CallExpr) or val.name != "Shadow":
        raise NwikiError("expected Shadow(...)")
    if val.args:
        raise NwikiError(
            "Shadow uses labeled args only: x= y= blur= color="
        )
    allowed = frozenset({"x", "y", "blur", "color"})
    for key in val.kwargs:
        if key not in allowed:
            raise NwikiError(f"unknown Shadow arg {key!r}")
    x = val.kwargs.get("x", 0)
    y = val.kwargs.get("y", 0)
    blur = val.kwargs.get("blur", 0)
    for name, n in (("x", x), ("y", y), ("blur", blur)):
        if not isinstance(n, (int, float)):
            raise NwikiError(f"Shadow.{name} must be a number")
    if float(blur) < 0:
        raise NwikiError("Shadow.blur must be >= 0")
    parts = [
        f"{_num_str(x)}px",
        f"{_num_str(y)}px",
        f"{_num_str(blur)}px",
    ]
    color_val = val.kwargs.get("color")
    if color_val is not None:
        parts.append(_paint_css(color_val, lower=True))
    return " ".join(parts)


def _radius_css(val) -> str:
    if isinstance(val, (int, float)):
        return f"{_num_str(val)}px"
    return _layout_length_css(val)


def _num_str(n) -> str:
    if isinstance(n, float) and n.is_integer():
        return str(int(n))
    if isinstance(n, int):
        return str(n)
    if isinstance(n, float):
        return str(n)
    raise NwikiError(f"expected number, got {type(n).__name__}")


def render_table(table: Element) -> str:
    ctx = {
        "align": table.attrs.get("align"),
        "width": table.attrs.get("width"),
        "borderColor": table.attrs.get("borderColor"),
        "bgColor": table.attrs.get("bgColor"),
        "hoisted": False,
        "rowspan_counters": [],
    }
    rows_out: list[str] = []
    for row in table.children:
        if row.name != "TableRow":
            raise NwikiError(f"Table child must be TableRow, got {row.name}")
        rows_out.append(render_row(row, ctx))
    return "\n".join(rows_out)


def _col_logical_width(col: Element) -> int:
    col_span = col.attrs.get("colSpan")
    if isinstance(col_span, int) and col_span > 1:
        return col_span
    if isinstance(col_span, float) and int(col_span) > 1:
        return int(col_span)
    return 1


def _col_row_span(col: Element) -> int:
    row_span = col.attrs.get("rowSpan")
    if isinstance(row_span, int) and row_span > 1:
        return row_span
    if isinstance(row_span, float) and int(row_span) > 1:
        return int(row_span)
    return 1


def _column_is_empty(col: Element) -> bool:
    if col.children:
        return False
    if col.attrs.get("colSpan") is not None:
        return False
    if col.attrs.get("rowSpan") is not None:
        return False
    if col.attrs.get("bgColor") is not None:
        return False
    if col.attrs.get("width") is not None:
        return False
    if col.attrs.get("alignment") is not None:
        return False
    if col.attrs.get("nopad") is True:
        return False
    return True


def _rowspan_slot_occupied(counters: list[int], col_idx: int) -> bool:
    return col_idx < len(counters) and counters[col_idx] > 0


def render_row(row: Element, ctx: dict) -> str:
    # namuwiki: || cell1 || cell2 ||
    # Mutate shared table ctx so table* hoist persists across rows.
    ctx["rowBgColor"] = row.attrs.get("bgColor")
    ctx["rowHoisted"] = False
    counters: list[int] = ctx.setdefault("rowspan_counters", [])
    for i in range(len(counters)):
        if counters[i] > 0:
            counters[i] -= 1

    cells: list[str] = []
    col_idx = 0
    for col in row.children:
        if col.name != "TableColumn":
            raise NwikiError("TableRow children must be TableColumn")

        if _column_is_empty(col):
            if _rowspan_slot_occupied(counters, col_idx):
                col_idx += 1
                continue
            cells.append(render_column_inner(col, ctx))
            col_idx += _col_logical_width(col)
            continue

        while _rowspan_slot_occupied(counters, col_idx):
            col_idx += 1

        if _rowspan_slot_occupied(counters, col_idx):
            raise NwikiError(
                "TableColumn with content inside a rowSpan-covered column; "
                "omit the covered column on continuation rows"
            )

        rs = _col_row_span(col)
        if rs > 1:
            while len(counters) <= col_idx:
                counters.append(0)
            counters[col_idx] = rs

        cells.append(render_column_inner(col, ctx))
        col_idx += _col_logical_width(col)

    return "||" + "||".join(cells) + "||"


def render_column_inner(col: Element, ctx: dict) -> str:
    """Return one cell's interior (no surrounding ||)."""
    prefixes: list[str] = []
    col_span = col.attrs.get("colSpan")
    if isinstance(col_span, int) and col_span > 1:
        prefixes.append(f"<-{col_span}>")
    elif isinstance(col_span, float) and int(col_span) > 1:
        prefixes.append(f"<-{int(col_span)}>")

    row_span = col.attrs.get("rowSpan")
    if isinstance(row_span, int) and row_span > 1:
        prefixes.append(f"<|{row_span}>")
    elif isinstance(row_span, float) and int(row_span) > 1:
        prefixes.append(f"<|{int(row_span)}>")

    width = col.attrs.get("width")
    if width is not None:
        prefixes.append(f"<width={_layout_length(width)}>")

    nopad = col.attrs.get("nopad")
    if nopad is True:
        prefixes.append("<nopad>")

    alignment = col.attrs.get("alignment")
    if alignment is not None:
        prefixes.append(_cell_align_prefix(alignment))

    if not ctx["hoisted"]:
        ctx["hoisted"] = True
        if ctx.get("align") is not None:
            prefixes.append(f"<tablealign={_enum_name(ctx['align'])}>")
        if ctx.get("width") is not None:
            prefixes.append(f"<tablewidth={_layout_length(ctx['width'])}>")
        if ctx.get("borderColor") is not None:
            prefixes.append(f"<tablebordercolor={_hex(ctx['borderColor'])}>")
        if ctx.get("bgColor") is not None:
            prefixes.append(f"<tablebgcolor={_hex(ctx['bgColor'])}>")

    if not ctx.get("rowHoisted") and ctx.get("rowBgColor") is not None:
        ctx["rowHoisted"] = True
        prefixes.append(f"<rowbgcolor={_hex(ctx['rowBgColor'])}>")

    bg = col.attrs.get("bgColor")
    has_title = any(c.name == "TitleText" for c in col.children)
    if bg is not None:
        if has_title:
            # Profile header sugar: color column downward + white text
            prefixes.append(f"<colbgcolor={_hex(bg)}>")
            prefixes.append("<colcolor=#fff>")
        else:
            prefixes.append(f"<bgcolor={_hex(bg)}>")

    body = render_inline_children(col.children, delimiter=col.attrs.get("delimiter"))
    prefix = "".join(prefixes)
    if not body:
        return f"{prefix} "
    if prefix:
        return f"{prefix} {body} "
    if body.startswith("'''"):
        return f" {body} "
    return f"{body} "


def render_inline_children(
    children: list[Element], *, delimiter: object | None
) -> str:
    delim = delimiter if isinstance(delimiter, str) else None
    pieces: list[str] = []
    i = 0
    while i < len(children):
        ch = children[i]
        if ch.name == "Comment":
            # sticky to previous — should not happen as first without prior
            pieces.append(render_comment(ch))
            i += 1
            continue

        chunk = render_element(ch, table_ctx=None)
        # attach following comments without delimiter
        j = i + 1
        while j < len(children) and children[j].name == "Comment":
            chunk += render_comment(children[j])
            j += 1

        if pieces and delim is not None:
            # delimiter between chunks (not before first)
            pieces.append(delim)
        pieces.append(chunk)
        i = j
    return "".join(pieces)


def render_title_text(el: Element) -> str:
    text = _eval_text_attr(el.attrs.get("text", ""))
    inner = "'''" + text + "'''"
    # size +1 always; nest color outside size (namuwiki one directive per {{{}}})
    text = "{{{+1 " + inner + "}}}"
    color = el.attrs.get("color")
    if color is not None:
        # {{{#RRGGBB {{{+1 '''…'''}}}} / dual {{{#light,#dark {{{+1 '''…'''}}}}
        text = "{{{" + _hex(color, lower=True) + " " + text + "}}}"
    return text


def render_text(el: Element) -> str:
    text = _eval_text_attr(el.attrs.get("text", ""))
    weight = el.attrs.get("weight")
    size = el.attrs.get("size")
    deco = el.attrs.get("decoration")
    color = el.attrs.get("color")

    deco_names: list[str] = []
    if deco is not None:
        if isinstance(deco, list):
            deco_names = [_enum_name(x) for x in deco]
        else:
            deco_names = [_enum_name(deco)]

    italic = "italic" in deco_names
    bold = weight is not None and _enum_name(weight).lower() == "bold"

    # Inside-out: italic → bold → underline → line-through → size → color
    if italic:
        text = _wrap_wiki_italic(text)

    if bold:
        # Namuwiki: ''' ''bold italic'' ''' (spaces keep markers distinct)
        text = f"''' {text} '''" if italic else _wrap_wiki_bold(text)

    if "underline" in deco_names:
        text = f"__{text}__"
    if "line-through" in deco_names:
        text = f"--{text}--"

    # One namuwiki directive per {{{}}} — nest size then color
    step = _size_step(size) if size is not None else 0
    if step != 0:
        sign = f"+{step}" if step > 0 else str(step)
        text = f"{{{{{{{sign} {text}}}}}}}"
    if color is not None:
        hex_s = _hex(color, lower=True)
        text = f"{{{{{{{hex_s} {text}}}}}}}"

    # bgColor / fontFamily: inline #!wiki style (merge into one wrapper).
    # Dual theme bg → light-dark() via _paint_css. Outer alignment/wordBreak
    # stay on a block wrapper so the chip does not stretch to 100% width.
    inline_styles: list[str] = ["display: inline"]
    bg = el.attrs.get("bgColor")
    if bg is not None:
        inline_styles.append(f"background: {_paint_css(bg, lower=True)}")
    font_family = el.attrs.get("fontFamily")
    if font_family is not None:
        inline_styles.append(
            f"font-family: {_font_family_css(font_family)}"
        )
    if bg is not None or font_family is not None:
        text = (
            '{{{#!wiki style="'
            + "; ".join(inline_styles)
            + '"\n'
            + text
            + "\n}}}"
        )

    alignment = el.attrs.get("alignment")
    word_break = el.attrs.get("wordBreak")
    line_height = el.attrs.get("lineHeight")
    if alignment is not None or word_break is not None or line_height is not None:
        styles = ["display: block", "width: 100%"]
        if alignment is not None:
            aname = _enum_name(alignment)
            if aname not in ("left", "center", "right"):
                raise NwikiError(f"unknown Text alignment .{aname}")
            styles.append(f"text-align: {aname}")
        if word_break is not None:
            wb = _enum_name(word_break)
            styles.append(f"word-break: {_word_break_css(wb)}")
        if line_height is not None:
            styles.append(_line_height_namu_style(line_height))
        text = (
            '{{{#!wiki style="'
            + "; ".join(styles)
            + '"\n'
            + text
            + "\n}}}"
        )

    return text


def _wrap_wiki_italic(text: str) -> str:
    return f"''{text}''"


def _wrap_wiki_bold(text: str) -> str:
    return f"'''{text}'''"


_FONT_FAMILY_CSS = {
    "serif": "serif",
    "sansserif": "sans-serif",
    "monospace": "monospace",
    "cursive": "cursive",
    "fantasy": "fantasy",
}


def _font_family_css(val) -> str:
    """Text fontFamily=.serif|.sansSerif|.monospace|.cursive|.fantasy → CSS."""
    name = _enum_name(val)
    key = name.replace("-", "").lower()
    css = _FONT_FAMILY_CSS.get(key)
    if css is None:
        raise NwikiError(
            "Text fontFamily expected .serif, .sansSerif, .monospace, "
            f".cursive, or .fantasy, got .{name}"
        )
    return css


_YOUTUBE_ID_RE = re.compile(
    r"(?:youtu\.be/|youtube\.com/embed/|youtube\.com/shorts/)"
    r"([\w-]{11})"
)
_YOUTUBE_V_RE = re.compile(r"[?&]v=([\w-]{11})")


def _youtube_video_id(url: str) -> str | None:
    u = url.strip()
    if not u:
        return None
    m = _YOUTUBE_ID_RE.search(u)
    if m:
        return m.group(1)
    m = _YOUTUBE_V_RE.search(u)
    if m:
        return m.group(1)
    return None


def render_youtube(el: Element) -> str:
    url = _eval_text_attr(el.attrs.get("url"))
    if not url:
        return ""
    vid = _youtube_video_id(url)
    if not vid:
        return ""
    width = el.attrs.get("width")
    if width is not None:
        w = _layout_length(width)
        return f"[youtube({vid}, width={w})]"
    return f"[youtube({vid}, width=100%)]"


def render_image(el: Element) -> str:
    file_name = el.attrs.get("fileName")
    if not isinstance(file_name, str):
        raise NwikiError("Image requires fileName string")
    opts: list[str] = []
    w = el.attrs.get("width")
    h = el.attrs.get("height")
    if w is not None:
        opts.append(f"width={_layout_length(w)}")
    if h is not None:
        opts.append(f"height={_layout_length(h)}")
    scale = el.attrs.get("scale")
    if scale is not None:
        sname = _enum_name(scale).lower()
        if sname == "fit":
            opts.append("object-fit=contain")
        elif sname == "fill":
            opts.append("object-fit=fill")
        else:
            raise NwikiError(
                f"Image scale expected .fit or .fill, got .{sname}"
            )
    inner = f"파일:{file_name}"
    markup = (
        f"[[{inner}|{'&'.join(opts)}]]" if opts else f"[[{inner}]]"
    )
    # namuwiki [[파일:…]] has no CSS border/shadow — wrap like a mini Box.
    wrap: list[str] = []
    if el.attrs.get("border") is not None:
        wrap.append(f"border: {_border_css(el.attrs['border'])}")
    if el.attrs.get("shadow") is not None:
        wrap.append(f"box-shadow: {_shadow_css(el.attrs['shadow'])}")
    if wrap:
        style = (
            "display: inline-block; "
            + "; ".join(wrap)
            + "; box-sizing: border-box"
        )
        return '{{{#!wiki style="' + style + '"\n' + markup + "\n}}}"
    return markup


def render_link(el: Element) -> str:
    to_doc = el.attrs.get("toDocument")
    to_ext = el.attrs.get("toExternal")
    if to_doc is not None and to_ext is not None:
        raise NwikiError("Link cannot take both toDocument and toExternal")
    if isinstance(to_doc, str):
        target = resolve_to_document(to_doc, _render_document_name)
    elif isinstance(to_ext, str):
        target = to_ext
    else:
        raise NwikiError("Link requires toDocument or toExternal")

    label_attr = el.attrs.get("label")
    if el.children:
        label = render_inline_children(el.children, delimiter=None)
        out = f"[[{target}|{label}]]"
    elif isinstance(label_attr, str):
        out = f"[[{target}|{label_attr}]]"
    else:
        out = f"[[{target}]]"

    # Outer '''[[…]]''' — self-link safe (unlike Text weight inside the label).
    weight = el.attrs.get("weight")
    if weight is not None:
        wname = _enum_name(weight).lower()
        if wname == "bold":
            out = _wrap_wiki_bold(out)
        elif wname != "regular":
            raise NwikiError(f"Link weight expected .bold or .regular, got .{wname}")
    return out


def render_comment(el: Element) -> str:
    if "text" in el.attrs and el.attrs["text"] is not None:
        body = _eval_text_attr(el.attrs["text"])
    else:
        body = render_inline_children(el.children, delimiter=None)
    label = el.attrs.get("label")
    if label is not None:
        label_str = _eval_text_attr(label)
        if not label_str.strip():
            raise NwikiError("Comment label must not be empty")
        return f"[*{label_str} {body}]"
    return f"[* {body}]"


def _eval_text_attr(val) -> str:
    if isinstance(val, str):
        return val
    if isinstance(val, InterpString):
        out: list[str] = []
        for p in val.parts:
            if p.kind == "literal":
                out.append(str(p.value))
            else:
                out.append(_eval_expr(p.value))
        return "".join(out)
    if val is None:
        return ""
    return _eval_expr(val)


def _eval_expr(expr) -> str:
    if isinstance(expr, str):
        return expr
    if isinstance(expr, CallExpr):
        if expr.name == "age":
            return f"[age({_date_arg(expr)})]"
        if expr.name == "dday":
            return f"[dday({_date_arg(expr)})]"
        raise NwikiError(f"unsupported call in text: {expr.name}")
    if isinstance(expr, MemberAccess):
        raise NwikiError(f"unresolved member {'.'.join(expr.parts)}")
    raise NwikiError(f"cannot evaluate {type(expr).__name__}")


def _date_arg(call: CallExpr) -> str:
    if not call.args:
        raise NwikiError("age/dday require Date(...)")
    d = call.args[0]
    if not isinstance(d, CallExpr) or d.name != "Date":
        raise NwikiError("age/dday expect Date(...)")
    y = int(d.kwargs["year"])
    m = int(d.kwargs["month"])
    day = int(d.kwargs["day"])
    return f"{y:04d}-{m:02d}-{day:02d}"


def _cell_align_prefix(val) -> str:
    """Namuwiki cell alignment: <:> / <(> / <)>."""
    name = _enum_name(val)
    mapping = {
        "center": "<:>",
        "left": "<(>",
        "right": "<)>",
    }
    if name not in mapping:
        raise NwikiError(f"unknown TableColumn alignment .{name}")
    return mapping[name]


def _enum_name(val) -> str:
    if isinstance(val, EnumRef):
        return val.name
    if isinstance(val, str):
        return val.lstrip(".")
    if isinstance(val, MemberAccess) and val.parts:
        # TextWeight.bold → bold
        return val.parts[-1]
    raise NwikiError(f"expected enum, got {type(val).__name__}")


def _size_step(val) -> int:
    if isinstance(val, CallExpr) and val.name == "step":
        if not val.args:
            raise NwikiError("step() requires argument")
        return int(val.args[0])
    raise NwikiError("size expected .step(n)")


def _layout_length(val) -> str:
    if isinstance(val, CallExpr) and val.name == "LayoutLength":
        if not val.args:
            raise NwikiError("LayoutLength requires length")
        n = val.args[0]
        # int-looking floats
        if isinstance(n, float) and n.is_integer():
            n_s = str(int(n))
        else:
            n_s = str(int(n)) if isinstance(n, int) else str(n)
        unit = EnumRef(name="point")
        if len(val.args) > 1:
            unit = val.args[1]
        elif "type" in val.kwargs:
            unit = val.kwargs["type"]
        uname = _enum_name(unit) if not isinstance(unit, EnumRef) else unit.name
        # also EnumRef
        if isinstance(unit, EnumRef):
            uname = unit.name
        if uname == "percent":
            return f"{n_s}%"
        return n_s
    if isinstance(val, (int, float)):
        return str(int(val))
    raise NwikiError("expected LayoutLength")


def _hex(val, *, lower: bool = False) -> str:
    from .paint import paint_to_wiki

    return paint_to_wiki(val, lower=lower)


def _paint_css(val, *, lower: bool = False) -> str:
    """Solid paint for CSS style attrs. Dual HexColor → light-dark(#l, #d)."""
    if isinstance(val, EnumRef) and val.name == "transparent":
        return "transparent"
    if isinstance(val, str) and val.lower() == "transparent":
        return "transparent"
    if isinstance(val, CallExpr) and val.name == "RgbaColor":
        return _rgba_css(val)
    from .paint import paint_to_css

    return paint_to_css(val, lower=lower)


def _rgba_css(val: CallExpr) -> str:
    if len(val.args) < 3:
        raise NwikiError("RgbaColor requires r, g, b[, a]")
    r, g, b = (int(val.args[0]), int(val.args[1]), int(val.args[2]))
    a = float(val.args[3]) if len(val.args) > 3 else float(val.kwargs.get("a", 1))
    for c, name in ((r, "r"), (g, "g"), (b, "b")):
        if c < 0 or c > 255:
            raise NwikiError(f"RgbaColor {name} must be 0...255")
    if a < 0 or a > 1:
        raise NwikiError("RgbaColor alpha must be 0...1")
    a_s = str(int(a)) if isinstance(a, float) and a.is_integer() else str(a)
    return f"rgba({r}, {g}, {b}, {a_s})"


def _opacity_css(val) -> str:
    if not isinstance(val, (int, float)):
        raise NwikiError("opacity expected number 0...1")
    n = float(val)
    if n < 0 or n > 1:
        raise NwikiError("opacity must be 0...1")
    if isinstance(val, float) and val.is_integer() or isinstance(val, int):
        return str(int(n))
    return str(n)


def _background_css(val) -> str:
    if isinstance(val, list):
        if not val:
            raise NwikiError("background list is empty")
        return ", ".join(_background_layer_css(x) for x in val)
    return _background_layer_css(val)


def _background_layer_css(val) -> str:
    if isinstance(val, CallExpr):
        if val.name in ("LinearGradient", "RepeatingLinearGradient"):
            return _linear_gradient_css(val)
        if val.name == "RadialGradient":
            return _radial_gradient_css(val)
        if val.name == "ConicGradient":
            return _conic_gradient_css(val)
        if val.name in ("HexColor", "RgbaColor"):
            return _paint_css(val, lower=True)
    if isinstance(val, EnumRef) and val.name == "transparent":
        return "transparent"
    if isinstance(val, str):
        return _paint_css(val, lower=True)
    raise NwikiError("background expected Gradient, HexColor, or list")


def _linear_gradient_css(val: CallExpr) -> str:
    prefix = (
        "repeating-linear-gradient"
        if val.name == "RepeatingLinearGradient"
        else "linear-gradient"
    )
    direction, stops = _split_gradient_args(val)
    if not stops:
        raise NwikiError(f"{val.name} requires color stops")
    head = _gradient_direction_css(direction) if direction is not None else None
    stop_s = ", ".join(_color_stop_css(s) for s in stops)
    if head:
        return f"{prefix}({head}, {stop_s})"
    return f"{prefix}({stop_s})"


def _radial_gradient_css(val: CallExpr) -> str:
    shape = ".circle"
    if val.args and isinstance(val.args[0], EnumRef):
        shape = val.args[0].name
    elif "shape" in val.kwargs:
        shape = _enum_name(val.kwargs["shape"])
    shape_css = "circle" if shape in ("circle", ".circle") else shape.lstrip(".")

    at_x = val.kwargs.get("atX")
    at_y = val.kwargs.get("atY")
    at_part = ""
    if at_x is not None or at_y is not None:
        x = _gradient_percent(at_x if at_x is not None else 50)
        y = _gradient_percent(at_y if at_y is not None else 50)
        at_part = f" at {x} {y}"

    stops = [
        a
        for a in val.args
        if not (isinstance(a, EnumRef) and a.name in ("circle", "ellipse"))
    ]
    if "stops" in val.kwargs and isinstance(val.kwargs["stops"], list):
        stops = val.kwargs["stops"]
    if not stops:
        raise NwikiError("RadialGradient requires color stops")
    stop_s = ", ".join(_color_stop_css(s) for s in stops)
    return f"radial-gradient({shape_css}{at_part}, {stop_s})"


def _conic_gradient_css(val: CallExpr) -> str:
    """ConicGradient(from=? atX=? atY=? ColorStop…|paint…) → conic-gradient(…)."""
    head_parts: list[str] = []
    from_angle = val.kwargs.get("from")
    if from_angle is not None:
        if not isinstance(from_angle, (int, float)):
            raise NwikiError("ConicGradient from= expected number (degrees)")
        head_parts.append(f"from {_num_str(from_angle)}deg")

    at_x = val.kwargs.get("atX")
    at_y = val.kwargs.get("atY")
    if at_x is not None or at_y is not None:
        x = _gradient_percent(at_x if at_x is not None else 50)
        y = _gradient_percent(at_y if at_y is not None else 50)
        head_parts.append(f"at {x} {y}")

    stops = list(val.args)
    if "stops" in val.kwargs and isinstance(val.kwargs["stops"], list):
        stops = val.kwargs["stops"]
    if not stops:
        raise NwikiError("ConicGradient requires color stops")
    stop_s = ", ".join(
        _color_stop_css(s, angle_unit=True) for s in stops
    )
    if head_parts:
        return f"conic-gradient({' '.join(head_parts)}, {stop_s})"
    return f"conic-gradient({stop_s})"


def _split_gradient_args(val: CallExpr) -> tuple[object | None, list]:
    direction = val.kwargs.get("direction")
    if direction is None:
        direction = val.kwargs.get("to")
    angle = val.kwargs.get("angle")
    if direction is None and angle is not None:
        direction = ("angle", angle)

    args = list(val.args)
    if direction is None and args:
        first = args[0]
        if isinstance(first, EnumRef) and first.name.startswith("to"):
            direction = first
            args = args[1:]
        elif isinstance(first, (int, float)):
            direction = ("angle", first)
            args = args[1:]

    if "stops" in val.kwargs and isinstance(val.kwargs["stops"], list):
        return direction, val.kwargs["stops"]
    return direction, args


def _gradient_direction_css(direction) -> str:
    if isinstance(direction, tuple) and direction and direction[0] == "angle":
        return f"{_num_str(direction[1])}deg"
    if isinstance(direction, (int, float)):
        return f"{_num_str(direction)}deg"
    name = _enum_name(direction)
    mapping = {
        "toRight": "to right",
        "toLeft": "to left",
        "toTop": "to top",
        "toBottom": "to bottom",
        "toTopRight": "to top right",
        "toTopLeft": "to top left",
        "toBottomRight": "to bottom right",
        "toBottomLeft": "to bottom left",
        "right": "to right",
        "left": "to left",
        "top": "to top",
        "bottom": "to bottom",
    }
    if name not in mapping:
        raise NwikiError(f"unknown GradientDirection .{name}")
    return mapping[name]


def _color_stop_css(val, *, angle_unit: bool = False) -> str:
    if isinstance(val, CallExpr) and val.name == "ColorStop":
        if not val.args:
            raise NwikiError("ColorStop requires color")
        color = _paint_css(val.args[0], lower=True)
        at = val.kwargs.get("at", val.args[1] if len(val.args) > 1 else None)
        until = val.kwargs.get("until", val.args[2] if len(val.args) > 2 else None)
        parts = [color]
        pos = _gradient_angle if angle_unit else _gradient_percent
        if at is not None:
            parts.append(pos(at))
        if until is not None:
            parts.append(pos(until))
        return " ".join(parts)
    return _paint_css(val, lower=True)


def _gradient_percent(val) -> str:
    if isinstance(val, CallExpr) and val.name == "LayoutLength":
        return _layout_length_css(val)
    if isinstance(val, (int, float)):
        return f"{_num_str(val)}%"
    raise NwikiError("gradient position expected number (%) or LayoutLength")


def _gradient_angle(val) -> str:
    """Conic ColorStop positions → Ndeg."""
    if isinstance(val, (int, float)):
        return f"{_num_str(val)}deg"
    raise NwikiError("conic ColorStop at/until expected number (degrees)")

