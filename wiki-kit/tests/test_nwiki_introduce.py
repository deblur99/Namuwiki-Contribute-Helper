"""Golden test for examples/introduce.nwiki → namuwiki raw."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys

sys.path.insert(0, str(ROOT))

from engine.nwiki.pipeline import build_nwiki  # noqa: E402
from engine.nwiki.validate import validate_document  # noqa: E402
from engine.nwiki.parser import parse_file  # noqa: E402
from engine.nwiki.resolve import resolve_imports  # noqa: E402
from engine.nwiki.errors import NwikiError  # noqa: E402
from engine.nwiki.ast import Element  # noqa: E402


class IntroduceGoldenTest(unittest.TestCase):
    def test_matches_golden(self) -> None:
        got = build_nwiki(ROOT / "examples" / "introduce.nwiki").rstrip("\n")
        exp = (ROOT / "fixtures" / "introduce.golden.md").read_text(encoding="utf-8").rstrip(
            "\n"
        )
        self.assertEqual(got, exp)

    def test_row_requires_column(self) -> None:
        doc = parse_file(str(ROOT / "examples" / "ProfileTable.nwiki"))
        # inject illegal child
        table = doc.template[0]
        row = table.children[0]
        row.children = [Element(name="Text", attrs={"text": "x"}, children=[])]
        with self.assertRaises(NwikiError):
            validate_document(doc)

    def test_resolve_import(self) -> None:
        doc = parse_file(str(ROOT / "examples" / "introduce.nwiki"))
        resolved = resolve_imports(doc)
        self.assertTrue(any(e.name == "Table" for e in resolved.template))
        self.assertFalse(any(e.name == "ProfileTable" for e in resolved.template))

    def test_profile_table_props_from_callsite(self) -> None:
        markup = build_nwiki(ROOT / "examples" / "introduce.nwiki")
        self.assertIn("{{{+1 '''김마리'''}}}", markup)
        self.assertNotIn("props.name", markup)

    def test_comment_label(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        plain = parse_document(
            "<template><Text text=\"a\" /><Comment text=\"15학번\" /></template>\n"
        )
        self.assertIn("[* 15학번]", render_document(plain))

        named = parse_document(
            '<template><Text text="공연" />'
            '<Comment text="첫 단독공연 설명." label="첫단독" />'
            "</template>\n"
        )
        self.assertIn("[*첫단독 첫 단독공연 설명.]", render_document(named))

    def test_title_text_color(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <TitleText text="김마리" color=HexColor("#fff") />
  <TitleText text="듀얼" color=HexColor(light="#8e8e8e" dark="#ffffff") />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("{{{#fff {{{+1 '''김마리'''}}}}}", out)
        self.assertIn("{{{#8e8e8e,#ffffff {{{+1 '''듀얼'''}}}}}", out)

    def test_call_args_space_separated_rejects_comma_and_colon(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        ok = parse_document(
            """
<template>
  <Text text="x" color=HexColor(light="#fff" dark="#000") />
  <Image fileName="a.png" width=LayoutLength(100 .percent) />
  <Image fileName="b.png" width=LayoutLength(140)
    border=Border(width=1 style=.solid color=#222) />
</template>
"""
        )
        out = render_document(ok)
        self.assertIn("#fff,#000", out)
        self.assertIn("width=100%", out)
        self.assertIn("border: 1px solid #222", out)
        self.assertIn("[[파일:b.png|width=140]]", out)
        self.assertIn("display: inline-block", out)

        with self.assertRaises(NwikiError) as cm_comma:
            parse_document(
                '<template><Text text="x" color=HexColor(light="#fff", dark="#000") /></template>'
            )
        self.assertIn("',' is only for lists", str(cm_comma.exception))

        with self.assertRaises(NwikiError) as cm_colon:
            parse_document(
                '<template><Text text="x" color=HexColor(light: "#fff" dark: "#000") /></template>'
            )
        self.assertIn("use 'light=…'", str(cm_colon.exception))

        # lists still use commas
        doc_list = parse_document(
            """
<template>
  <Text text="x" decoration=[.line-through, .italic] />
</template>
"""
        )
        render_document(doc_list)

    def test_text_font_family(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        mono = parse_document(
            '<template><Text text="code" fontFamily=.monospace /></template>'
        )
        validate_document(mono)
        out = render_document(mono)
        self.assertIn('font-family: monospace', out)
        self.assertIn("display: inline", out)
        self.assertIn("code", out)

        serif = parse_document(
            '<template><Text text="본문" fontFamily=.serif '
            'bgColor=#eee /></template>'
        )
        validate_document(serif)
        out2 = render_document(serif)
        self.assertIn("font-family: serif", out2)
        self.assertIn("background:", out2)
        # single inline wiki wrapper
        self.assertEqual(out2.count("{{{#!wiki style="), 1)
        self.assertIn("sans-serif", render_document(
            parse_document(
                '<template><Text text="a" fontFamily=.sansSerif /></template>'
            )
        ))

        with self.assertRaises(NwikiError) as cm:
            bad = parse_document(
                '<template><Text text="x" fontFamily=.comicSans /></template>'
            )
            validate_document(bad)
        self.assertIn("fontFamily", str(cm.exception))

    def test_image_scale_object_fit(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        fit = parse_document(
            '<template><Image fileName="a.png" width=LayoutLength(120) '
            "height=LayoutLength(80) scale=.fit /></template>"
        )
        validate_document(fit)
        out_fit = render_document(fit)
        self.assertIn("width=120", out_fit)
        self.assertIn("height=80", out_fit)
        self.assertIn("object-fit=contain", out_fit)

        fill = parse_document(
            '<template><Image fileName="a.png" width=LayoutLength(120) '
            "height=LayoutLength(80) scale=.fill /></template>"
        )
        validate_document(fill)
        self.assertIn("object-fit=fill", render_document(fill))

        with self.assertRaises(NwikiError) as cm:
            bad = parse_document(
                '<template><Image fileName="a.png" width=LayoutLength(120) '
                "scale=.fit /></template>"
            )
            validate_document(bad)
        self.assertIn("requires height", str(cm.exception))
        self.assertIn("width is set", str(cm.exception))

        with self.assertRaises(NwikiError) as cm_h:
            bad_h = parse_document(
                '<template><Image fileName="a.png" height=LayoutLength(80) '
                "scale=.fit /></template>"
            )
            validate_document(bad_h)
        self.assertIn("requires width", str(cm_h.exception))

        with self.assertRaises(NwikiError) as cm2:
            bad2 = parse_document(
                '<template><Image fileName="a.png" width=LayoutLength(1) '
                "height=LayoutLength(1) scale=.cover /></template>"
            )
            validate_document(bad2)
        self.assertIn(".fit or .fill", str(cm2.exception))

    def test_box_image_shadow(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <Box shadow=Shadow(x=2 y=0 blur=4 color=#222)>
    <Text text="a" />
  </Box>
  <Image fileName="c.png" width=LayoutLength(80)
    shadow=Shadow(x=0 y=2 blur=8 color=HexColor("#000")) />
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertIn("box-shadow: 2px 0px 4px #222", out)
        self.assertIn("box-shadow: 0px 2px 8px #000", out)
        self.assertIn("[[파일:c.png|width=80]]", out)

        with self.assertRaises(NwikiError) as cm:
            bad = parse_document(
                '<template><Text text="x" shadow=Shadow(x=1 y=1) /></template>'
            )
            validate_document(bad)
        self.assertIn("Box/Image-only", str(cm.exception))

        with self.assertRaises(NwikiError) as cm_blur:
            bad2 = parse_document(
                '<template><Box shadow=Shadow(blur=-1)><Text text="x" /></Box></template>'
            )
            validate_document(bad2)
        self.assertIn("blur", str(cm_blur.exception))

    def test_component_inner_error_points_at_call_site(self) -> None:
        """Errors inside ProfileTable.nwiki underline <ProfileTable> in the parent."""
        import tempfile
        from pathlib import Path

        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document
        from engine.nwiki.validate import validate_document

        td = Path(tempfile.mkdtemp())
        (td / "components").mkdir()
        (td / "components" / "ProfileTable.nwiki").write_text(
            "props {\n  name: string\n}\n"
            "<template>\n"
            '  <Text text="${props.name}" color=HexColor(light="#fff") />\n'
            "</template>\n",
            encoding="utf-8",
        )
        parent = (
            'document("t")\n'
            'import ProfileTable from "./components/ProfileTable.nwiki"\n'
            "<template>\n"
            '  <ProfileTable name="테스트" />\n'
            "</template>\n"
        )
        (td / "index.nwiki").write_text(parent, encoding="utf-8")
        expect = parent.index("ProfileTable name")  # tag name start
        doc = parse_document(parent, path=str(td / "index.nwiki"))
        with self.assertRaises(NwikiError) as cm:
            validate_document(resolve_document(doc))
        self.assertEqual(cm.exception.index, expect)
        self.assertIn("light= and dark=", str(cm.exception))

    def test_validate_hexcolor_missing_dark_has_attr_index(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document
        from engine.nwiki.validate import validate_document

        bad = 'HexColor(light="#FFFFFF")'
        src = (
            'document("t")\n'
            "<template>\n"
            f'  <Text text="x" color={bad} />\n'
            "</template>\n"
        )
        expect = src.index(bad)
        doc = parse_document(src)
        resolved = resolve_document(doc)
        with self.assertRaises(NwikiError) as cm:
            validate_document(resolved)
        self.assertEqual(cm.exception.index, expect)
        self.assertIn("light= and dark=", str(cm.exception))

    def test_text_size_and_color_nested(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <Text text="김마리" size=.step(1) color=HexColor("#ffffff") />
  <Text text="관련 문서" size=.step(-1) weight=.bold color=HexColor("#fff") />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("{{{#ffffff {{{+1 김마리}}}}}", out)
        self.assertIn("{{{#fff {{{-1 '''관련 문서'''}}}}}", out)
        self.assertNotIn("{{{+1 #ffffff", out)
        self.assertNotIn("{{{-1 #fff", out)

    def test_text_word_break_keep_all(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        both = parse_document(
            """
<template>
  <Text text="2025.05.06 발매" alignment=.center wordBreak=.keepAll
    size=.step(-1) color=HexColor("#8e8e93") />
</template>
"""
        )
        out = render_document(both)
        self.assertIn(
            '{{{#!wiki style="display: block; width: 100%; '
            'text-align: center; word-break: keep-all"',
            out,
        )
        self.assertIn("{{{#8e8e93 {{{-1 2025.05.06 발매}}}}}", out)

        wb_only = parse_document(
            """
<template>
  <Text text="발매" wordBreak=.keepAll />
</template>
"""
        )
        wb_out = render_document(wb_only)
        self.assertIn(
            '{{{#!wiki style="display: block; width: 100%; word-break: keep-all"',
            wb_out,
        )
        self.assertIn("발매", wb_out)

    def test_text_line_height(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        lh_only = parse_document(
            """
<template>
  <Text text="본문" lineHeight=1.75 />
</template>
"""
        )
        out = render_document(lh_only)
        self.assertIn(
            '{{{#!wiki style="display: block; width: 100%; '
            "font: 1em/1.75em math; font-family: revert; font-weight: inherit",
            out,
        )

        combined = parse_document(
            """
<template>
  <Text text="가사" alignment=.left wordBreak=.keepAll lineHeight=1.6
    color=HexColor("#fff") />
</template>
"""
        )
        cout = render_document(combined)
        self.assertIn("text-align: left", cout)
        self.assertIn("word-break: keep-all", cout)
        self.assertIn("font: 1em/1.6em math", cout)

    def test_youtube_embed(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <YouTube url="https://www.youtube.com/watch?v=V4wE9zq-kSo" />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("[youtube(V4wE9zq-kSo, width=100%)]", out)

    def test_text_bg_color_inline(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <Text text="발매" alignment=.center bgColor=HexColor("#222222")
    color=HexColor("#ffffff") />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn(
            '{{{#!wiki style="display: block; width: 100%; text-align: center"',
            out,
        )
        self.assertIn(
            '{{{#!wiki style="display: inline; background: #222222"',
            out,
        )
        self.assertIn("{{{#ffffff 발매}}}", out)
        outer = out.index(
            '{{{#!wiki style="display: block; width: 100%; text-align: center"'
        )
        inner = out.index(
            '{{{#!wiki style="display: inline; background: #222222"'
        )
        self.assertLess(outer, inner)

        bg_only = parse_document(
            """
<template>
  <Text text="칩" bgColor=HexColor(light="#eee" dark="#333") />
</template>
"""
        )
        bg_out = render_document(bg_only)
        self.assertIn(
            '{{{#!wiki style="display: inline; '
            'background: light-dark(#eee, #333)"',
            bg_out,
        )
        self.assertNotIn("display: block", bg_out)
        self.assertNotIn("background-color: #eee,#333", bg_out)

    def test_include_frame_sugar(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            'includeFrame("접근 제한")\nincludeFrame("틀:이미있음")\ninclude("기타")\n'
            "<template></template>\n"
        )
        out = render_document(doc)
        self.assertIn("[include(틀:접근 제한)]", out)
        self.assertIn("[include(틀:이미있음)]", out)
        self.assertIn("[include(기타)]", out)
        self.assertNotIn("[include(틀:틀:이미있음)]", out)

    def test_common_frames_golden(self) -> None:
        got = build_nwiki(ROOT / "examples" / "common_frames.nwiki").rstrip("\n")
        exp = (ROOT / "fixtures" / "common_frames.golden.md").read_text(
            encoding="utf-8"
        ).rstrip("\n")
        self.assertEqual(got, exp)

    def test_doc_comment_strip(self) -> None:
        from engine.nwiki.parser import parse_document, strip_comments
        from engine.nwiki.render import render_document

        src = (
            '/// Component docs\n'
            '/// more **md**\n'
            'includeFrame(.adult)\n'
            "<template>\n"
            "  /// before heading\n"
            '  <Heading title="x" />\n'
            "</template>\n"
        )
        cleaned = strip_comments(src)
        self.assertNotIn("///", cleaned)
        out = render_document(parse_document(src))
        self.assertIn("[include(틀:선정성)]", out)
        self.assertIn("[목차]", out)
        self.assertIn("== x ==", out)

    def test_line_comment_strip(self) -> None:
        from engine.nwiki.parser import parse_document, strip_comments
        from engine.nwiki.render import render_document

        src = (
            "// file header note\n"
            'includeFrame(.adult) // trailing\n'
            '/// keep-as-doc-then-strip\n'
            "<template>\n"
            '  <!-- html note -->\n'
            '  <Heading title="http://example.com/x" />\n'
            '  <Text text="a // not comment" />\n'
            "</template>\n"
        )
        cleaned = strip_comments(src)
        self.assertNotIn("file header note", cleaned)
        self.assertNotIn("trailing", cleaned)
        self.assertNotIn("keep-as-doc", cleaned)
        self.assertNotIn("html note", cleaned)
        self.assertIn("http://example.com/x", cleaned)
        self.assertIn("a // not comment", cleaned)
        out = render_document(parse_document(src))
        self.assertIn("[include(틀:선정성)]", out)
        self.assertIn("http://example.com/x", out)
        self.assertIn("a // not comment", out)

    def test_common_frame_associated_and_flat(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        a = render_document(
            parse_document(
                'includeFrame(.discussion("표제어"))\n<template></template>\n'
            )
        )
        b = render_document(
            parse_document(
                'includeFrame(.discussion "표제어")\n<template></template>\n'
            )
        )
        self.assertEqual(a, b)
        self.assertIn("[include(틀:토론 중, 토론사유=표제어)]", a)

    def test_disambiguation_pairs(self) -> None:
        from engine.nwiki.errors import NwikiError
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        out = render_document(
            parse_document(
                """
includeFrame(.disambiguation(
  "동명의 보이그룹" "K-POP(아이돌)"
  "트래비스 스캇의 동명의 싱글" "K-POP(Travis Scott)"
  "영미권에서 사용되는 약물의 속어" "케타민"
))
<template></template>
"""
            )
        )
        self.assertEqual(
            out,
            "[include(틀:다른 뜻, "
            "설명1=동명의 보이그룹, 문서명1=K-POP(아이돌), "
            "설명2=트래비스 스캇의 동명의 싱글, 문서명2=K-POP(Travis Scott), "
            "설명3=영미권에서 사용되는 약물의 속어, 문서명3=케타민)]",
        )

        with self.assertRaises(NwikiError) as ctx:
            render_document(
                parse_document(
                    'includeFrame(.disambiguation("설명만"))\n<template></template>\n'
                )
            )
        self.assertIn("even number", str(ctx.exception))

    def test_spacing_partial_longhands(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            "<template>\n"
            "  <Box margin=Spacing(top=4) padding=Spacing(horizontal=8)>\n"
            '    <Text text="x" />\n'
            "  </Box>\n"
            "</template>\n"
        )
        out = render_document(doc)
        self.assertIn("margin-top: 4px", out)
        self.assertNotIn("margin: 4px", out)
        self.assertNotIn("margin-right", out)
        self.assertIn("padding-left: 8px", out)
        self.assertIn("padding-right: 8px", out)
        self.assertNotIn("padding: 0", out)

    def test_box_header_golden(self) -> None:
        got = build_nwiki(ROOT / "examples" / "box_header.nwiki").rstrip("\n")
        exp = (ROOT / "fixtures" / "box_header.golden.md").read_text(
            encoding="utf-8"
        ).rstrip("\n")
        self.assertEqual(got, exp)

    def test_hex_color_rgb3_and_rgb6(self) -> None:
        from engine.nwiki.render import _norm_hex

        self.assertEqual(_norm_hex("#fff"), "#fff")
        self.assertEqual(_norm_hex("#FFF", lower=True), "#fff")
        self.assertEqual(_norm_hex("87CEEB"), "#87CEEB")
        self.assertEqual(_norm_hex("#87CEEB", lower=True), "#87ceeb")
        with self.assertRaises(NwikiError):
            _norm_hex("#12")
        with self.assertRaises(NwikiError) as ctx4:
            _norm_hex("#1234")
        self.assertIn("RRGGBBAA", str(ctx4.exception))
        with self.assertRaises(NwikiError) as ctx8:
            _norm_hex("#12345678")
        self.assertIn("RRGGBBAA", str(ctx8.exception))
        with self.assertRaises(NwikiError):
            _norm_hex("#ggg")

    def test_heading_paragraph(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <Heading title="개요">
    <Text text="소개" />
    <Heading title="스포일러" collapsed=true>
      <Text text="숨긴 본문" />
    </Heading>
  </Heading>
  <Heading title="여담" />
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertTrue(out.startswith("[목차]\n[clearfix]\n== 개요 =="))
        self.assertIn("소개", out)
        self.assertIn("===# 스포일러 #===", out)
        self.assertIn("숨긴 본문", out)
        self.assertIn("== 여담 ==", out)

        bad_level = parse_document(
            '<template><Heading level=2 title="x" /></template>'
        )
        with self.assertRaises(NwikiError) as ctx:
            validate_document(bad_level)
        self.assertIn("level", str(ctx.exception))

        # depth 2 + 5 nests → depth 7 exceeds max
        deep = "<template><Heading title='a'>" + "".join(
            f"<Heading title='d{i}'>" for i in range(5)
        ) + "<Text text='x' />" + ("</Heading>" * 5) + "</Heading></template>"
        bad_deep = parse_document(deep)
        with self.assertRaises(NwikiError):
            validate_document(bad_deep)

    def test_heading_link_and_toc(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <Quote><Text text="앞" /></Quote>
  <Heading title="음반" toDocument="/음반 목록" />
  <Heading title="외부" toExternal="https://example.com" />
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertIn("> 앞\n[목차]\n[clearfix]\n== [[/음반 목록|", out)
        self.assertIn("font-weight: normal", out)
        self.assertIn("\n음반}}]] ==", out)
        self.assertIn("== [[https://example.com|", out)
        self.assertIn("\n외부}}]] ==", out)

        both = parse_document(
            '<template><Heading title="x" toDocument="a" toExternal="b" /></template>'
        )
        with self.assertRaises(NwikiError):
            validate_document(both)

        no_heading = parse_document(
            '<template><Quote><Text text="만" /></Quote></template>'
        )
        out2 = render_document(no_heading)
        self.assertNotIn("[목차]", out2)

    def test_document_relative_todocument(self) -> None:
        from engine.nwiki.docpath import resolve_to_document
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        self.assertEqual(
            resolve_to_document("./음반 목록", "김마리(가수)"),
            "김마리(가수)/음반 목록",
        )
        self.assertEqual(
            resolve_to_document("../공연 목록", "김마리(가수)/음반 목록"),
            "김마리(가수)/공연 목록",
        )
        self.assertEqual(
            resolve_to_document(r"\./음반 목록", "김마리(가수)"),
            "./음반 목록",
        )
        self.assertEqual(
            resolve_to_document(r"\../공연 목록", None),
            "../공연 목록",
        )
        self.assertEqual(
            resolve_to_document("\\\\./음반 목록", None),
            "\\./음반 목록",
        )
        self.assertEqual(resolve_to_document("음반 목록", None), "음반 목록")
        self.assertEqual(
            resolve_to_document("단국대학교/학부#s-3.10.3", None),
            "단국대학교/학부#s-3.10.3",
        )

        # nwiki string unescape: "\\./x" → value \./x → literal ./x
        esc = parse_document(
            'document("A")\n'
            '<template><Link toDocument="\\\\./x" /></template>\n'
        )
        validate_document(esc)
        self.assertEqual(esc.template[0].attrs["toDocument"], "\\./x")
        self.assertIn("[[./x]]", render_document(esc))

        doc = parse_document(
            """
document("김마리(가수)")
<template>
  <Heading title="음반" toDocument="./음반 목록" />
  <Link toDocument="./응원법" />
  <Link toDocument="./응원법" label="응원" />
</template>
"""
        )
        self.assertEqual(doc.document_name, "김마리(가수)")
        validate_document(doc)
        out = render_document(doc)
        self.assertIn("== [[김마리(가수)/음반 목록|", out)
        self.assertIn("font-weight: normal", out)
        self.assertIn("음반", out)
        self.assertIn("[[김마리(가수)/응원법]]", out)
        self.assertIn("[[김마리(가수)/응원법|응원]]", out)

        bold_link = parse_document(
            """
document("김마리(가수)")
<template>
  <Link toDocument="김마리(가수)" weight=.bold label="김마리" />
  <Link toDocument="김마리(가수)" weight=.bold>
    <Text text="소개" color=HexColor("#fff") />
  </Link>
</template>
"""
        )
        validate_document(bold_link)
        bold_out = render_document(bold_link)
        self.assertIn("'''[[김마리(가수)|김마리]]'''", bold_out)
        self.assertIn("'''[[김마리(가수)|{{{#fff 소개}}}]]'''", bold_out)
        self.assertNotIn("|[[김마리(가수)|'''", bold_out)
        self.assertNotIn("|'''김마리''']]", bold_out)

        bad_w = parse_document(
            '<template><Link toDocument="a" weight=.light label="a" /></template>'
        )
        with self.assertRaises(NwikiError):
            validate_document(bad_w)

        sub = parse_document(
            """
document("김마리(가수)/음반 목록")
<template>
  <Link toDocument="../공연 목록" />
</template>
"""
        )
        validate_document(sub)
        self.assertIn(
            "[[김마리(가수)/공연 목록]]", render_document(sub)
        )

        with self.assertRaises(NwikiError):
            parse_document('document("a")\ndocument("b")\n')

        missing = parse_document(
            '<template><Link toDocument="./x" /></template>'
        )
        with self.assertRaises(NwikiError):
            validate_document(missing)

        no_parent = parse_document(
            'document("김마리(가수)")\n'
            '<template><Link toDocument="../x" /></template>\n'
        )
        with self.assertRaises(NwikiError):
            validate_document(no_parent)

    def test_quote_block(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <Quote>
    <Text text="인용구" weight=.bold />
  </Quote>
  <Quote>
    <Text text="첫 줄" />
    <br />
    <Text text="둘째" />
  </Quote>
  <Quote>
    <Link toDocument="가수" label="문서" />
    <Space />
    <Text text="본문" />
  </Quote>
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertIn("> '''인용구'''", out)
        self.assertIn("> 첫 줄[br]둘째", out)
        self.assertIn("> [[가수|문서]] 본문", out)

    def test_list_bullet_only_on_first_line(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <List>
    <ListItem>
      <Text text="한 줄" />
    </ListItem>
    <ListItem>
      <Box display=.inline>
        <Text text="본문" />
        <Link toDocument="곡" label="링크" />
      </Box>
    </ListItem>
    <ListItem>
      <Text text="상위" />
      <List>
        <ListItem>
          <Text text="하위" />
        </ListItem>
      </List>
    </ListItem>
  </List>
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertIn(" · 한 줄", out)
        self.assertIn(' · {{{#!wiki style="display: inline"', out)
        self.assertIn("본문[[곡|링크]]", out)
        self.assertIn("}}}", out)
        # Continuations must not become extra bullets.
        wiki_block = out[out.index(" · {{{#!wiki") : out.index("}}}") + 3]
        self.assertEqual(wiki_block.count(" · "), 1)
        self.assertIn(" · 상위\n  · 하위", out)

    def test_heading_br_between_inline_boxes_is_blank_line(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            """
<template>
  <Heading title="개요">
    <Box display=.inline>
      <Text text="A" />
    </Box>
    <br />
    <Box display=.inline>
      <Text text="B" />
    </Box>
  </Heading>
</template>
"""
        )
        validate_document(doc)
        out = render_document(doc)
        self.assertIn("== 개요 ==", out)
        self.assertIn('}}}\n\n{{{#!wiki style="display: inline"', out)
        self.assertNotIn("}}}\n[br]\n{{{#!wiki", out)

    def test_bold_text_leading_apostrophe(self) -> None:
        """Bold wraps with '''…''' even when text starts/ends with '."""
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <Quote>
    <Text text="'말랑해'는 애칭이다." weight=.bold />
  </Quote>
  <Text text="끝'" weight=.bold />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("> ''''말랑해'는 애칭이다.'''", out)
        self.assertIn("'''끝''''", out)
        self.assertNotIn("&#39;", out)

    def test_text_italic_and_decoration(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <Quote>
    <Text text="밑줄" decoration=[.underline] />
  </Quote>
  <Quote>
    <Text text="기울임" decoration=[.italic] />
  </Quote>
  <Quote>
    <Text text="굵기울" weight=.bold decoration=[.italic] />
  </Quote>
  <Quote>
    <Text text="취소기울" decoration=[.line-through, .italic] />
  </Quote>
  <Text text="취소" decoration=[.line-through] />
  <Text text="둘다" decoration=[.underline, .line-through] />
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("> __밑줄__", out)
        self.assertIn("> ''기울임''", out)
        self.assertIn("> ''' ''굵기울'' '''", out)
        self.assertIn("> --''취소기울''--", out)
        self.assertIn("--취소--", out)
        self.assertIn("--__둘다__--", out)

    def test_opacity_and_gradients(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            """
<template>
  <Box
    opacity=0.5
    background=LinearGradient(.toRight HexColor("#FFB9B9") HexColor("#FFFDBB"))>
    <Text text="x" />
  </Box>
  <Box
    background=LinearGradient(
 direction=.toRight 
 ColorStop(HexColor("#AFEEEE") at=65) 
 ColorStop(HexColor("#4682B4") at=80)
 )>
    <Text text="y" />
  </Box>
  <Box
    bgColor=HexColor("#fff")
    background=RadialGradient(.circle atX=50 atY=0 HexColor("#000") ColorStop(.transparent at=30))
    opacity=1>
    <Text text="z" />
  </Box>
  <Box background=RgbaColor(255 255 255 0.875)>
    <Text text="a" />
  </Box>
  <Box
    background=ConicGradient(
      from=135
      atX=90
      atY=75
      ColorStop(HexColor("#A1A16A") at=90)
      ColorStop(.transparent at=0)
    )>
    <Text text="c" />
  </Box>
</template>
"""
        )
        out = render_document(doc)
        self.assertIn("opacity: 0.5", out)
        self.assertIn(
            "background: linear-gradient(to right, #ffb9b9, #fffdbb)", out
        )
        self.assertIn(
            "linear-gradient(to right, #afeeee 65%, #4682b4 80%)", out
        )
        self.assertIn("background-color: #fff", out)
        self.assertIn(
            "radial-gradient(circle at 50% 0%, #000, transparent 30%)", out
        )
        self.assertIn("background: rgba(255, 255, 255, 0.875)", out)
        self.assertIn(
            "conic-gradient(from 135deg at 90% 75%, #a1a16a 90deg, transparent 0deg)",
            out,
        )

    def test_json_import_golden(self) -> None:
        got = build_nwiki(ROOT / "examples" / "with_data.nwiki").rstrip("\n")
        exp = (ROOT / "fixtures" / "with_data.golden.md").read_text(
            encoding="utf-8"
        ).rstrip("\n")
        self.assertEqual(got, exp)

    def test_json_import_missing_file(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document

        doc = parse_document(
            'import("./missing.json")\n<template><Text text="x" /></template>\n',
            path=str(ROOT / "examples" / "with_data.nwiki"),
        )
        with self.assertRaises(NwikiError):
            resolve_document(doc)

    def test_json_import_unknown_key(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document

        doc = parse_document(
            'import DesignSystem from "./data/design-system.json"\n'
            '<template><Text text="${DesignSystem.nope}" /></template>\n',
            path=str(ROOT / "examples" / "with_data.nwiki"),
        )
        with self.assertRaises(NwikiError) as ctx:
            resolve_document(doc)
        self.assertIn("unknown data key", str(ctx.exception))

    def test_json_import_named_from(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            'import DesignSystem from "./data/design-system.json"\n'
            "<template>\n"
            '  <Text text="${DesignSystem.accentColor}" />\n'
            "</template>\n",
            path=str(ROOT / "examples" / "with_data.nwiki"),
        )
        resolved = resolve_document(doc)
        self.assertEqual(
            resolved.data_namespaces["DesignSystem"]["accentColor"], "#87CEEB"
        )
        out = render_document(resolved)
        self.assertIn("#87CEEB", out)

    def test_script_rejected(self) -> None:
        from engine.nwiki.parser import parse_document

        with self.assertRaises(NwikiError) as ctx:
            parse_document(
                "<script></script>\n<template><Text text=\"x\" /></template>\n"
            )
        self.assertIn("<script>", str(ctx.exception))

    def test_props_required_and_unknown(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document

        comp = ROOT / "examples" / "_tmp_props_comp.nwiki"
        comp.write_text(
            "props {\n  name: string\n}\n"
            "<template><Text text=\"${props.name}\" /></template>\n",
            encoding="utf-8",
        )
        self.addCleanup(lambda: comp.unlink(missing_ok=True))
        page = (
            f'import Comp from "./{comp.name}"\n'
            "<template><Comp /></template>\n"
        )
        doc = parse_document(page, path=str(ROOT / "examples" / "introduce.nwiki"))
        with self.assertRaises(NwikiError) as ctx:
            resolve_document(doc)
        self.assertIn("missing required prop", str(ctx.exception))

        page2 = (
            f'import Comp from "./{comp.name}"\n'
            '<template><Comp name="a" extra="b" /></template>\n'
        )
        doc2 = parse_document(page2, path=str(ROOT / "examples" / "introduce.nwiki"))
        with self.assertRaises(NwikiError) as ctx2:
            resolve_document(doc2)
        self.assertIn("unknown prop", str(ctx2.exception))

        # Component file alone: declared props must not raise unknown prop.
        standalone = parse_document(
            comp.read_text(encoding="utf-8"), path=str(comp)
        )
        resolve_document(standalone)

        bad = parse_document(
            "props {\n  name: string\n}\n"
            '<template><Text text="${props.missing}" /></template>\n',
            path=str(comp),
        )
        with self.assertRaises(NwikiError) as ctx3:
            resolve_document(bad)
        self.assertIn("unknown prop", str(ctx3.exception))

    def test_standalone_empty_map_without_stub_errors(self) -> None:
        """Opening AlbumCard alone without stub: field walks are build errors."""
        import tempfile
        from pathlib import Path

        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            card = root / "AlbumCard.nwiki"
            card.write_text(
                "props {\n"
                "  album: {\n"
                "    title: string,\n"
                "    cover: string,\n"
                "    tracks: [string],\n"
                "  },\n"
                "}\n"
                "<template>\n"
                '  <Text text="${props.album.cover}" />\n'
                '  <Text text="${props.album.title}" />\n'
                "  <ForEach in=props.album.tracks item=track>\n"
                '    <Text text="${track.name}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            with self.assertRaises(NwikiError) as ctx:
                build_nwiki(card)
            self.assertIn("unknown field", str(ctx.exception))

    def test_stub_block_seeds_standalone_props(self) -> None:
        """stub { } literals seed page props for standalone preview."""
        import tempfile
        from pathlib import Path

        from engine.nwiki.parser import parse_document
        from engine.nwiki.pipeline import build_nwiki

        src = (
            "props {\n"
            "  album: {\n"
            "    title: string,\n"
            "    cover: string,\n"
            "  },\n"
            "}\n"
            "<template>\n"
            '  <Text text="${props.album.title}" />\n'
            '  <Text text="${props.album.cover}" />\n'
            "</template>\n"
            "stub {\n"
            "  album: {\n"
            '    title: "테스트 앨범",\n'
            '    cover: "파일:cover.jpg",\n'
            "  },\n"
            "}\n"
        )
        doc = parse_document(src, path="AlbumCard.nwiki")
        self.assertEqual(doc.stub_data["album"]["title"], "테스트 앨범")
        self.assertEqual(doc.stub_data["album"]["cover"], "파일:cover.jpg")

        comma_stub = (
            "props { album: { title: string, cover: string } }\n"
            "<template><Text text=\"x\" /></template>\n"
            "stub {\n"
            "  album: {\n"
            '    section: "싱글",\n'
            '    title: "기억을 안아주는 방법",\n'
            '    cover: "",\n'
            "  },\n"
            "}\n"
        )
        doc2 = parse_document(comma_stub, path="AlbumCard.nwiki")
        self.assertEqual(doc2.stub_data["album"]["section"], "싱글")
        self.assertEqual(doc2.stub_data["album"]["title"], "기억을 안아주는 방법")

        bad_stub = (
            "props { album: { title: string, cover: string } }\n"
            "<template><Text text=\"x\" /></template>\n"
            "stub {\n"
            "  album: {\n"
            '    section: "싱글"\n'
            '    title: "x",\n'
            "  }\n"
            "}\n"
        )
        with self.assertRaises(NwikiError):
            parse_document(bad_stub, path="bad.nwiki")

        with tempfile.TemporaryDirectory() as td:
            card = Path(td) / "AlbumCard.nwiki"
            card.write_text(src, encoding="utf-8")
            out = build_nwiki(card)
            self.assertIn("테스트 앨범", out)
            self.assertIn("파일:cover.jpg", out)

    def test_stub_unknown_key_errors(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document

        doc = parse_document(
            "props {\n"
            "  album: {\n"
            "    title: string,\n"
            "  },\n"
            "}\n"
            "<template><Text text=\"x\" /></template>\n"
            'stub { missing: "nope" }\n',
            path="x.nwiki",
        )
        with self.assertRaises(NwikiError) as ctx:
            resolve_document(doc)
        self.assertIn("unknown stub key", str(ctx.exception))

    def test_props_shape_parse_and_stub_validation(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document

        doc = parse_document(
            "props {\n"
            "  album: {\n"
            "    title: string,\n"
            "    tracks: [string],\n"
            "  },\n"
            "}\n"
            "<template><Text text=\"x\" /></template>\n",
            path="shape.nwiki",
        )
        album = doc.prop_decls["album"]
        self.assertEqual(album.kind, "object")
        self.assertIsNotNone(album.fields)
        self.assertEqual(set(album.fields), {"title", "tracks"})
        self.assertEqual(album.fields["title"].kind, "string")
        self.assertEqual(album.fields["tracks"].kind, "list")

        missing = parse_document(
            "props {\n"
            "  album: {\n"
            "    title: string,\n"
            "    cover: string,\n"
            "  },\n"
            "}\n"
            "<template><Text text=\"x\" /></template>\n"
            "stub {\n"
            '  album: { title: "only" },\n'
            "}\n",
            path="missing.nwiki",
        )
        with self.assertRaises(NwikiError) as ctx:
            resolve_document(missing)
        self.assertIn("missing required field", str(ctx.exception))

        unknown = parse_document(
            "props {\n"
            "  album: {\n"
            "    title: string,\n"
            "  },\n"
            "}\n"
            "<template><Text text=\"x\" /></template>\n"
            "stub {\n"
            '  album: { title: "ok", extra: "nope" },\n'
            "}\n",
            path="unknown.nwiki",
        )
        with self.assertRaises(NwikiError) as ctx2:
            resolve_document(unknown)
        self.assertIn("unknown field", str(ctx2.exception))


    def test_optional_path_and_if_let(self) -> None:
        from engine.nwiki.pipeline import build_nwiki
        import tempfile
        from pathlib import Path

        src = (
            "props {\n"
            "  note: string?,\n"
            "  title: string,\n"
            "}\n"
            "<template>\n"
            '  <Text text=props.title />\n'
            "  if let n = props.note {\n"
            "    <Text text=n />\n"
            "  } else {\n"
            '    <Text text="없음" />\n'
            "  }\n"
            '  <Text text=props.note ?? "(기본)" />\n'
            "</template>\n"
            "stub {\n"
            '  title: "T",\n'
            '  note: "",\n'
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            page = Path(td) / "opt.nwiki"
            page.write_text(src, encoding="utf-8")
            out = build_nwiki(page)
            self.assertIn("T", out)
            self.assertIn("없음", out)
            self.assertIn("(기본)", out)

        src2 = (
            "props {\n"
            "  note: string?,\n"
            "  title: string,\n"
            "}\n"
            "<template>\n"
            "  <Text text=props.note? />\n"
            '  <Text text=props.title />\n'
            "</template>\n"
            "stub {\n"
            '  title: "Only",\n'
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            page = Path(td) / "omit.nwiki"
            page.write_text(src2, encoding="utf-8")
            out = build_nwiki(page)
            self.assertIn("Only", out)

    def test_if_let_bool_flag(self) -> None:
        from engine.nwiki.pipeline import build_nwiki
        import tempfile
        from pathlib import Path

        src = (
            "props {\n"
            "  on: bool,\n"
            "  off: bool,\n"
            "}\n"
            "<template>\n"
            "  if let _ = props.on {\n"
            '    <Text text="ON" />\n'
            "  }\n"
            "  if let _ = props.off {\n"
            '    <Text text="OFF" />\n'
            "  }\n"
            "</template>\n"
            "stub {\n"
            "  on: true,\n"
            "  off: false,\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            page = Path(td) / "flags.nwiki"
            page.write_text(src, encoding="utf-8")
            out = build_nwiki(page)
            self.assertIn("ON", out)
            self.assertNotIn("OFF", out)

    def test_kimmarie_frame_json_in_script(self) -> None:
        frame = (
            ROOT.parent / "김마리" / "components" / "Frame.nwiki"
        ).resolve()
        if not frame.is_file():
            self.skipTest("김마리/components/Frame.nwiki not present")
        from engine.nwiki.parser import parse_file

        parsed = parse_file(str(frame))
        self.assertEqual(parsed.document_name, "틀:김마리(가수)")
        out = build_nwiki(frame)
        self.assertIn("#87ceeb", out.lower())
        self.assertIn("<:>", out)
        self.assertIn("flex-direction: column", out)
        self.assertIn("<bgcolor=#ddd,#222>", out)
        self.assertIn("'''[[김마리(가수)|", out)
        self.assertIn("{{{#ffffff {{{+1 김마리}}}}}}", out)
        self.assertIn("{{{#ffffff {{{-1 관련 문서}}}}}}", out)
        self.assertNotIn("{{{+1 '''김마리'''}}}", out)

    def test_frame_sugar_and_design_system_defaults(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            'frame("테스트틀")\n'
            'import DesignSystem from "./data/design-system.json"\n'
            "<template>\n"
            '  <Text text="a" color=DesignSystem.defaultColor />\n'
            "  <Text text=\"b\" color=.hex(#abc) />\n"
            "  <Text text=\"c\" color=HexColor.white />\n"
            '  <Box background=DesignSystem.defaultBgColor>\n'
            '    <Text text="d" />\n'
            "  </Box>\n"
            "</template>\n",
            path=str(ROOT / "examples" / "with_data.nwiki"),
        )
        self.assertEqual(doc.document_name, "틀:테스트틀")
        from engine.nwiki.ast import CallExpr

        resolved = resolve_document(doc)
        ds = resolved.data_namespaces["DesignSystem"]
        self.assertIsInstance(ds["defaultColor"], CallExpr)
        self.assertEqual(ds["defaultColor"].kwargs["light"], "#222")
        self.assertEqual(ds["defaultColor"].kwargs["dark"], "#ddd")
        self.assertIsInstance(ds["defaultBgColor"], CallExpr)
        self.assertEqual(ds["accentColor"], "#87CEEB")
        self.assertIn("DesignSystem", resolved.data_namespaces)
        out = render_document(resolved)
        self.assertIn("{{{#222,#ddd a}}}", out)
        self.assertIn("{{{#abc b}}}", out)
        self.assertIn("{{{#fff c}}}", out)
        self.assertIn("background: light-dark(#ddd, #222)", out)

    def test_design_system_object_color_token(self) -> None:
        """JSON {light,dark} → DesignSystem.key paint; CSV HexColor/JSON rejected."""
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.ast import CallExpr
        from engine.nwiki.data_load import load_design_json
        from engine.nwiki.paint import paint_to_wiki
        from engine.nwiki.parser import parse_document
        from engine.nwiki.resolve import resolve_document
        from engine.nwiki.render import render_document

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "design-system.json").write_text(
                json.dumps(
                    {
                        "accentColor": {
                            "light": "#87CEEB",
                            "dark": "#144E69",
                        },
                        "white": "#ffffff",
                    }
                ),
                encoding="utf-8",
            )
            nwiki = root / "doc.nwiki"
            nwiki.write_text(
                'import DesignSystem from "./data/design-system.json"\n'
                "<template>\n"
                '  <Text text="a" color=DesignSystem.accentColor />\n'
                '  <Text text="b" color=HexColor(DesignSystem.accentColor) />\n'
                '  <Text text="c" color=HexColor(light=#87CEEB dark=#144E69) />\n'
                "</template>\n",
                encoding="utf-8",
            )
            doc = parse_document(nwiki.read_text(encoding="utf-8"), path=str(nwiki))
            resolved = resolve_document(doc)
            tok = resolved.data_namespaces["DesignSystem"]["accentColor"]
            self.assertIsInstance(tok, CallExpr)
            self.assertEqual(tok.name, "HexColor")
            out = render_document(resolved)
            self.assertIn("{{{#87ceeb,#144e69 a}}}", out)
            self.assertIn("{{{#87ceeb,#144e69 b}}}", out)
            self.assertIn("{{{#87ceeb,#144e69 c}}}", out)

        csv_json = Path(tempfile.mkdtemp()) / "bad.json"
        csv_json.write_text(
            '{"defaultColor": "#222,#ddd"}', encoding="utf-8"
        )
        with self.assertRaises(NwikiError) as ctx:
            load_design_json(csv_json)
        self.assertIn("CSV dual", str(ctx.exception))

        with self.assertRaises(NwikiError) as ctx2:
            paint_to_wiki(
                CallExpr(name="HexColor", args=["#222,#ddd"], kwargs={})
            )
        self.assertIn("HexColor(\"#L,#D\") removed", str(ctx2.exception))

        with self.assertRaises(NwikiError) as ctx3:
            from engine.nwiki.resolve import _lookup_data_key

            _lookup_data_key(
                {"accentColorLight": "#fff"}, "DesignSystem", "accentColor"
            )
        self.assertIn("unknown data key", str(ctx3.exception))

    def test_foreach_nested_album_list(self) -> None:
        from engine.nwiki.pipeline import build_nwiki

        out = build_nwiki(ROOT / "examples" / "foreach_albums.nwiki")
        self.assertIn("'''김마리'''", out)
        self.assertIn("'''정규 앨범'''", out)
        self.assertIn("러브레터", out)
        self.assertIn("'''EP 앨범'''", out)
        self.assertIn("Forest", out)
        self.assertIn("새파란 신드롬", out)
        self.assertIn("생일을 축하해!", out)
        self.assertIn("집순이 (With 김마리)", out)
        self.assertNotIn("ForEach", out)

    def test_foreach_inline_item(self) -> None:
        import tempfile
        from pathlib import Path

        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            page = Path(td) / "page.nwiki"
            page.write_text(
                "<template>\n"
                '  <ForEach in=["러브레터", "Forest"] item=title>\n'
                '    <Text text="${title}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            out = build_nwiki(page)
            self.assertIn("러브레터", out)
            self.assertIn("Forest", out)
            self.assertNotIn("ForEach", out)

    def test_foreach_item_with_key_errors(self) -> None:
        import tempfile
        from pathlib import Path

        from engine.nwiki.errors import NwikiError
        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            page = Path(td) / "page.nwiki"
            page.write_text(
                "<template>\n"
                '  <ForEach in=["a"] item=t key=i value=v>\n'
                '    <Text text="${t}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            with self.assertRaises(NwikiError) as ctx:
                build_nwiki(page)
            self.assertIn("cannot be combined", str(ctx.exception))

    def test_foreach_item_requires_list(self) -> None:
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.errors import NwikiError
        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "info.json").write_text(
                json.dumps({"albumList": {"정규": ["A"]}}, ensure_ascii=False),
                encoding="utf-8",
            )
            page = root / "page.nwiki"
            page.write_text(
                'import Info from "./data/info.json"\n'
                "<template>\n"
                "  <ForEach in=Info.albumList item=title>\n"
                '    <Text text="${title}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            with self.assertRaises(NwikiError) as ctx:
                build_nwiki(page)
            self.assertIn("requires in= to be a list", str(ctx.exception))

    def test_foreach_via_map_prop(self) -> None:
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "info.json").write_text(
                json.dumps(
                    {"albumList": {"정규": ["A"], "EP": ["B", "C"]}},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            page = root / "page.nwiki"
            page.write_text(
                'import Info from "./data/info.json"\n'
                "<template>\n"
                "  <ForEach in=Info.albumList key=section value=albums>\n"
                '    <Text text="${section}" weight=.bold />\n'
                "    <ForEach in=albums key=i value=title>\n"
                '      <Text text="${title}" />\n'
                "    </ForEach>\n"
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            out = build_nwiki(page)
            self.assertIn("'''정규'''", out)
            self.assertIn("A", out)
            self.assertIn("'''EP'''", out)
            self.assertIn("B", out)
            self.assertIn("C", out)

    def test_foreach_album_object_field_paths(self) -> None:
        """Album JSON shape: ForEach value=album → album.title / album.tracks."""
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.pipeline import build_nwiki

        albums = {
            "정규-1집": {
                "title": "러브레터",
                "released": "2023.10.30",
                "tracks": [
                    {"no": "1", "name": "오래도록 쓰여지게"},
                    {"no": "2", "name": "신세계"},
                ],
            },
            "EP-2집": {
                "title": "청청",
                "released": "2021.05.20",
                "tracks": [{"no": "1", "name": "맑음"}],
            },
        }
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "album-list.json").write_text(
                json.dumps(albums, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "types.nwiki").write_text(
                "type Track {\n"
                "  no: string,\n"
                "  name: string,\n"
                "}\n"
                "type Album {\n"
                "  title: string,\n"
                "  released: string,\n"
                "  tracks: [Track],\n"
                "}\n",
                encoding="utf-8",
            )
            (root / "nwiki.json").write_text(
                '{"title":"test"}', encoding="utf-8"
            )
            (root / "AlbumCard.nwiki").write_text(
                "props {\n"
                "  album: Album,\n"
                "}\n"
                "<template>\n"
                '  <Text text="${props.album.title}" weight=.bold />\n'
                '  <Text text="${props.album.released}" />\n'
                "  <ForEach in=props.album.tracks item=track>\n"
                '    <Text text="${track.name}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            page = root / "page.nwiki"
            page.write_text(
                'import Albums from "./data/album-list.json" values=Album\n'
                'import AlbumCard from "./AlbumCard.nwiki"\n'
                "<template>\n"
                "  <ForEach in=Albums key=id value=album>\n"
                '    <Text text="${album.title}" />\n'
                "    <ForEach in=album.tracks item=track>\n"
                '      <Text text="${track.no}-${track.name}" />\n'
                "    </ForEach>\n"
                "    <AlbumCard album=album />\n"
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            out = build_nwiki(page)
            self.assertIn("러브레터", out)
            self.assertIn("청청", out)
            self.assertIn("1-오래도록 쓰여지게", out)
            self.assertIn("2-신세계", out)
            self.assertIn("1-맑음", out)
            self.assertIn("'''러브레터'''", out)
            self.assertIn("2023.10.30", out)
            self.assertIn("오래도록 쓰여지게", out)

    def test_foreach_unknown_album_field_errors(self) -> None:
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.errors import NwikiError
        from engine.nwiki.pipeline import build_nwiki

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "album-list.json").write_text(
                json.dumps(
                    {"a": {"title": "T", "tracks": []}},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            page = root / "page.nwiki"
            page.write_text(
                'import Albums from "./data/album-list.json"\n'
                "<template>\n"
                "  <ForEach in=Albums key=id value=album>\n"
                '    <Text text="${album.missing}" />\n'
                "  </ForEach>\n"
                "</template>\n",
                encoding="utf-8",
            )
            with self.assertRaises(NwikiError) as ctx:
                build_nwiki(page)
            self.assertIn("unknown field", str(ctx.exception))

    def test_design_system_rejects_array(self) -> None:
        import json
        import tempfile
        from pathlib import Path

        from engine.nwiki.data_load import load_design_json

        p = Path(tempfile.mkdtemp()) / "design-system.json"
        p.write_text(json.dumps({"x": ["a"]}), encoding="utf-8")
        with self.assertRaises(NwikiError) as ctx:
            load_design_json(p)
        self.assertIn("string or", str(ctx.exception))

    def test_extension_rejected(self) -> None:
        from engine.nwiki.parser import parse_document

        with self.assertRaises(NwikiError) as ctx:
            parse_document(
                "extension DesignSystem {\n"
                "  static let x = HexColor(#fff)\n"
                "}\n"
                '<template><Text text="x" /></template>\n'
            )
        self.assertIn("extension is removed", str(ctx.exception))

    def test_box_flex_defaults_and_gap(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            "<template>\n"
            "  <Box display=.inlineFlex flexDirection=.row alignItems=.center gap=4>\n"
            '    <Text text="A" />\n'
            '    <Text text="B" />\n'
            "  </Box>\n"
            "  <Box justifyContent=.center alignItems=.flexStart>\n"
            '    <Text text="C" />\n'
            "  </Box>\n"
            "</template>\n"
        )
        out = render_document(doc)
        self.assertIn("display: inline-flex", out)
        self.assertIn("flex-direction: row", out)
        self.assertIn("gap: 4px", out)
        self.assertIn("display: flex", out)
        self.assertIn("flex-direction: column", out)
        self.assertIn("align-items: flex-start", out)
        self.assertIn("justify-content: center", out)

    def test_table_column_alignment_prefix(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            "<template>\n"
            "  <Table>\n"
            "    <TableRow>\n"
            "      <TableColumn alignment=.center>\n"
            '        <Text text="x" />\n'
            "      </TableColumn>\n"
            "    </TableRow>\n"
            "  </Table>\n"
            "</template>\n"
        )
        out = render_document(doc)
        self.assertIn("||<:>", out)

    def test_table_rowspan_continuation_row(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document

        doc = parse_document(
            "<template>\n"
            "  <Table>\n"
            "    <TableRow>\n"
            "      <TableColumn rowSpan=2>\n"
            '        <Text text="L" />\n'
            "      </TableColumn>\n"
            "      <TableColumn>\n"
            '        <Text text="R1" />\n'
            "      </TableColumn>\n"
            "    </TableRow>\n"
            "    <TableRow>\n"
            "      <TableColumn>\n"
            '        <Text text="R2" />\n'
            "      </TableColumn>\n"
            "    </TableRow>\n"
            "  </Table>\n"
            "</template>\n"
        )
        out = render_document(doc)
        lines = [ln for ln in out.splitlines() if ln.startswith("||")]
        self.assertEqual(len(lines), 2)
        self.assertIn("<|2>", lines[0])
        self.assertIn("L", lines[0])
        self.assertIn("R1", lines[0])
        self.assertIn("R2", lines[1])
        self.assertNotIn("|| ||", lines[1])

    def test_grid_row_major_and_capacity(self) -> None:
        from engine.nwiki.parser import parse_document
        from engine.nwiki.render import render_document
        from engine.nwiki.validate import validate_document

        doc = parse_document(
            "<template>\n"
            "  <Grid columns=3 rows=2 gap=8>\n"
            '    <Text text="A" />\n'
            '    <Text text="B" />\n'
            '    <Text text="C" />\n'
            '    <Text text="D" />\n'
            "  </Grid>\n"
            "</template>\n"
        )
        validate_document(doc)
        out = render_document(doc)
        # inline-block % — namuwiki drops flex/grid/calc (cells stuck left)
        self.assertIn("display: inline-block", out)
        self.assertIn("width: 31%", out)  # int(100/3) - 2
        self.assertIn("display: block", out)
        self.assertIn("width: 100%", out)
        self.assertNotIn("calc(", out)
        self.assertIn("margin: 4px", out)
        self.assertNotIn("min-width:", out)
        # document order A B C D → row0 then row1
        self.assertLess(out.index("A"), out.index("B"))
        self.assertLess(out.index("C"), out.index("D"))

        chrome = parse_document(
            "<template>\n"
            "  <Grid columns=2 rows=1 gap=2\n"
            "    margin=Spacing(8)\n"
            "    padding=Spacing(vertical=4 horizontal=6)\n"
            "    border=Border(width=3 style=.solid)\n"
            '    borderColor=#0a0\n'
            '    dividerColor=#fff\n'
            '    bgColor=#111\n'
            "    width=LayoutLength(80 .percent)\n"
            "    align=.center>\n"
            '    <Text text="L" />\n'
            '    <Text text="R" />\n'
            "  </Grid>\n"
            "</template>\n"
        )
        cout = render_document(chrome)
        self.assertIn("margin: 8px", cout)
        self.assertIn("padding: 4px 6px", cout)
        self.assertIn("border: 3px solid", cout)
        self.assertIn("border-color: #0a0", cout)
        # container bg = inner divider; cell wrappers get bgColor
        self.assertIn("display: block; width: 80%", cout)
        self.assertIn("text-align: center", cout)
        self.assertIn("display: inline-block; width: 48%", cout)
        self.assertIn("background-color: #fff", cout)
        self.assertIn("background-color: #111", cout)

        wrap = parse_document(
            "<template>\n"
            "  <Grid columns=3 rows=1 gap=8\n"
            "    cellMinWidth=LayoutLength(100)>\n"
            '    <Text text="1" />\n'
            '    <Text text="2" />\n'
            '    <Text text="3" />\n'
            "  </Grid>\n"
            "</template>\n"
        )
        wout = render_document(wrap)
        self.assertIn("width: 31%", wout)
        self.assertIn("min-width: 100px", wout)
        self.assertIn("display: inline-block", wout)

        over = parse_document(
            "<template>\n"
            "  <Grid columns=1 rows=1>\n"
            '    <Text text="1" />\n'
            '    <Text text="2" />\n'
            "  </Grid>\n"
            "</template>\n"
        )
        with self.assertRaises(NwikiError) as ctx:
            validate_document(over)
        self.assertIn("capacity", str(ctx.exception))


class TypesMarkTest(unittest.TestCase):
    def test_types_mark_without_template(self) -> None:
        from engine.nwiki.parser import parse_document

        src = (
            "<types />\n"
            "type Foo {\n"
            "  name: string,\n"
            "}\n"
        )
        doc = parse_document(src)
        self.assertTrue(doc.types_only)
        self.assertEqual(doc.template, [])
        self.assertIn("Foo", doc.type_decls)

    def test_missing_template_without_types_mark(self) -> None:
        from engine.nwiki.parser import parse_document

        with self.assertRaises(NwikiError) as ctx:
            parse_document("type Foo {\n  name: string,\n}\n")
        self.assertIn("template", str(ctx.exception).lower())

    def test_parse_types_file_unchanged(self) -> None:
        from engine.nwiki.parser import parse_types_file

        decls = parse_types_file(ROOT / "examples" / "types.nwiki")
        self.assertIn("Track", decls)
        self.assertIn("Album", decls)


if __name__ == "__main__":
    unittest.main()
