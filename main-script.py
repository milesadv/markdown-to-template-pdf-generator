#!/usr/bin/env python3
"""
PDF Generator
Converts markdown data packs into branded PDFs.

Usage:
  python3 kin_prepack_generator.py                              # All councils
  python3 kin_prepack_generator.py "Ashford Borough Council.md" # One council

The script looks for .md files in the same folder as itself.
Move this script alongside your council .md files and run it from there.
"""

import glob
import os
import re
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.pdfmetrics import stringWidth as sw
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

# ─── Register Unicode-capable fonts ──────────────────────────────────────────
_FD = "/usr/share/fonts/truetype/dejavu"
pdfmetrics.registerFont(TTFont("KIN", f"{_FD}/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("KIN-Bold", f"{_FD}/DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("KIN-Italic", f"{_FD}/DejaVuSans-Oblique.ttf"))
pdfmetrics.registerFont(TTFont("KIN-BoldItal", f"{_FD}/DejaVuSans-BoldOblique.ttf"))
registerFontFamily(
    "KIN", normal="KIN", bold="KIN-Bold", italic="KIN-Italic", boldItalic="KIN-BoldItal"
)

# ─── Brand palette ────────────────────────────────────────────────────────────
KIN_RED = colors.HexColor("#E74C3C")
KIN_BEIGE = colors.HexColor("#F2F0E8")  # slightly warmer beige
KIN_BLACK = colors.HexColor("#111111")
KIN_DGREY = colors.HexColor("#2D2D2D")
KIN_MGREY = colors.HexColor("#555555")
KIN_LGREY = colors.HexColor("#F4F4F4")
KIN_BGREY = colors.HexColor("#D0D0D0")
KIN_FOOTER = colors.HexColor("#999999")
KIN_LINK = colors.HexColor("#1155CC")

# ─── Page geometry ────────────────────────────────────────────────────────────
PAGE_W, PAGE_H = A4
ML, MR = 2.3 * cm, 2.3 * cm
MT, MB = 3.2 * cm, 3.0 * cm
CONTENT_W = PAGE_W - ML - MR

# ─── Workspace: folder where this script lives ───────────────────────────────
WORKSPACE = os.path.dirname(os.path.abspath(__file__))


# ══════════════════════════════════════════════════════════════════════════════
# COVER PAGE LOGO — 'kin' with black ♥ replacing the dot of the 'i'
# ══════════════════════════════════════════════════════════════════════════════
class KINLogo(Flowable):
    """
    Draws the 'kin' wordmark in black with a red ♥ sitting where
    the dot of the 'i' would normally be.  Uses the dotless-i (U+0131)
    so the regular dot is absent, then overlays the heart precisely above it.
    """

    _FONT = "KIN-Bold"
    _FS = 46  # main wordmark font size (pt)
    _HS_RATIO = 0.38  # heart font size as fraction of wordmark size (larger = rounder)
    # Approximate position of the i-dot in DejaVuSans Bold (as fraction of fs)
    # (measured empirically: cap-height ≈ 0.72, dot sits at ≈ 0.795)
    _DOT_Y = 0.795

    def __init__(self, content_width=None):
        Flowable.__init__(self)
        fs = self._FS
        fn = self._FONT
        hs = fs * self._HS_RATIO

        self._k_w = sw("k", fn, fs)
        self._i_w = sw("\u0131", fn, fs)  # dotless i — same metrics as 'i'
        self._n_w = sw("n", fn, fs)
        self._txt_w = self._k_w + self._i_w + self._n_w
        self._hs = hs

        self.width = content_width or CONTENT_W
        # height: from baseline (0) to top of heart glyph
        # heart baseline at _DOT_Y * fs, glyph ascends ~0.7 * hs above that
        self.height = self._DOT_Y * fs + hs * 0.85 + 2  # +2pt safety pad

    def draw(self):
        c = self.canv
        fs = self._FS
        fn = self._FONT
        hs = self._hs

        # Centre the wordmark horizontally
        x0 = (self.width - self._txt_w) / 2
        y0 = 0  # text baseline

        # Draw "k\u0131n" (dotless i) in black
        c.setFont(fn, fs)
        c.setFillColor(KIN_BLACK)
        c.drawString(x0, y0, "k\u0131n")

        # Overlay red heart at the dot position, centred over the 'ı'
        i_cx = x0 + self._k_w + self._i_w / 2
        heart_y = y0 + self._DOT_Y * fs  # baseline for heart glyph

        c.setFont(fn, hs)
        c.setFillColor(KIN_RED)
        c.drawCentredString(i_cx, heart_y, "\u2665")  # ♥


# ══════════════════════════════════════════════════════════════════════════════
# INTRO / SUMMARY BOX
# ══════════════════════════════════════════════════════════════════════════════
class IntroBox(Flowable):
    """Beige box with a KIN-red left stripe — used for section summaries."""

    _BORDER = 5
    _PAD_H = 14  # horizontal inner padding
    _PAD_V = 11  # vertical inner padding

    def __init__(self, text, style, width):
        Flowable.__init__(self)
        inner_w = width - self._BORDER - self._PAD_H * 2
        self._para = Paragraph(text, style)
        _, ph = self._para.wrap(inner_w, 9999)
        self.width = width
        self.height = ph + self._PAD_V * 2

    def draw(self):
        c = self.canv
        h = self.height
        w = self.width
        # Beige background
        c.setFillColor(KIN_BEIGE)
        c.roundRect(0, 0, w, h, 3, fill=1, stroke=0)
        # Red left stripe
        c.setFillColor(KIN_RED)
        c.rect(0, 0, self._BORDER, h, fill=1, stroke=0)
        # Text
        self._para.drawOn(c, self._BORDER + self._PAD_H, self._PAD_V)


# ══════════════════════════════════════════════════════════════════════════════
# STYLES
# ══════════════════════════════════════════════════════════════════════════════
def make_styles():
    s = {}

    # ── Cover ─────────────────────────────────────────────────────────────────
    s["cover_label"] = ParagraphStyle(
        "cover_label",
        fontName="KIN",
        fontSize=9,
        textColor=KIN_FOOTER,
        alignment=TA_CENTER,
        spaceAfter=10,
        letterSpacing=2,
    )
    s["cover_prepack"] = ParagraphStyle(
        "cover_prepack",
        fontName="KIN",
        fontSize=10.5,
        textColor=KIN_MGREY,
        alignment=TA_CENTER,
        spaceAfter=6,
    )
    s["cover_council"] = ParagraphStyle(
        "cover_council",
        fontName="KIN-Bold",
        fontSize=24,
        textColor=KIN_BLACK,
        alignment=TA_CENTER,
        leading=30,
        spaceAfter=24,
    )
    s["cover_byline"] = ParagraphStyle(
        "cover_byline",
        fontName="KIN",
        fontSize=9,
        textColor=KIN_FOOTER,
        alignment=TA_CENTER,
        spaceAfter=3,
    )

    # ── Section header ────────────────────────────────────────────────────────
    s["section"] = ParagraphStyle(
        "section",
        fontName="KIN-Bold",
        fontSize=13,
        textColor=KIN_RED,
        spaceBefore=22,
        spaceAfter=4,
        leading=17,
    )

    # ── Subsection header ─────────────────────────────────────────────────────
    s["subsection"] = ParagraphStyle(
        "subsection",
        fontName="KIN-Bold",
        fontSize=11,
        textColor=KIN_BLACK,
        spaceBefore=18,
        spaceAfter=7,
        leading=15,
    )

    # ── Sub-subsection header ─────────────────────────────────────────────────
    s["subsubsection"] = ParagraphStyle(
        "subsubsection",
        fontName="KIN-Bold",
        fontSize=10,
        textColor=KIN_MGREY,
        spaceBefore=10,
        spaceAfter=5,
        leading=14,
    )

    # ── Body text ─────────────────────────────────────────────────────────────
    s["body"] = ParagraphStyle(
        "body",
        fontName="KIN",
        fontSize=9.5,
        textColor=KIN_DGREY,
        alignment=TA_JUSTIFY,
        spaceAfter=8,
        leading=15,
    )

    # ── Bullet list ───────────────────────────────────────────────────────────
    s["bullet"] = ParagraphStyle(
        "bullet",
        fontName="KIN",
        fontSize=9.5,
        textColor=KIN_DGREY,
        alignment=TA_JUSTIFY,
        spaceAfter=5,
        leading=15,
        leftIndent=16,
        firstLineIndent=-12,
    )

    # ── Ordered list ─────────────────────────────────────────────────────────
    s["numbered"] = ParagraphStyle(
        "numbered",
        fontName="KIN",
        fontSize=9.5,
        textColor=KIN_DGREY,
        alignment=TA_JUSTIFY,
        spaceAfter=5,
        leading=15,
        leftIndent=16,
        firstLineIndent=-16,
    )

    # ── Intro / summary box text ──────────────────────────────────────────────
    s["intro"] = ParagraphStyle(
        "intro",
        fontName="KIN",
        fontSize=9.8,
        textColor=KIN_DGREY,
        alignment=TA_JUSTIFY,
        leading=16,
    )

    # ── Italic note (data unavailable, caveats, etc.) ─────────────────────────
    s["italic_note"] = ParagraphStyle(
        "italic_note",
        fontName="KIN-Italic",
        fontSize=9,
        textColor=KIN_FOOTER,
        spaceAfter=6,
        leading=14,
    )

    # ── Table ────────────────────────────────────────────────────────────────
    s["th"] = ParagraphStyle(
        "th", fontName="KIN-Bold", fontSize=8, textColor=colors.white, leading=11
    )
    s["td"] = ParagraphStyle(
        "td", fontName="KIN", fontSize=8.8, textColor=KIN_DGREY, leading=13
    )
    s["td_bold"] = ParagraphStyle(
        "td_bold", fontName="KIN-Bold", fontSize=8.8, textColor=KIN_DGREY, leading=13
    )

    return s


# ══════════════════════════════════════════════════════════════════════════════
# INLINE MARKDOWN → REPORTLAB XML
# ══════════════════════════════════════════════════════════════════════════════
def inline_md(text):
    """Convert markdown inline syntax to ReportLab Paragraph XML."""
    # 1. Escape XML-special chars first (before we introduce our own tags)
    text = text.replace("&", "&amp;")

    # 2. Markdown links → clickable PDF hyperlinks
    def make_link(m):
        display = m.group(1)
        url = m.group(2)
        return f'<a href="{url}"><font color="#1155CC">{display}</font></a>'

    text = re.sub(r"\[([^\]]+)\]\(([^\)]+)\)", make_link, text)

    # 3. Strip Obsidian [[wiki links]] — keep display text
    text = re.sub(
        r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda m: m.group(2) or m.group(1), text
    )

    # 4. Emphasis
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*\n]+?)\*", r"<i>\1</i>", text)
    text = re.sub(r"_([^_\n]+?)_", r"<i>\1</i>", text)

    return text


# ══════════════════════════════════════════════════════════════════════════════
# TABLE BUILDER
# ══════════════════════════════════════════════════════════════════════════════
def build_table(md_lines, styles, avail_w):
    """Parse a GFM markdown table into a styled ReportLab Table."""
    rows = []
    for line in md_lines:
        # Skip separator rows (--- :--- etc.)
        stripped = line.strip().strip("|")
        if re.match(r"^[\s\-:|]+$", stripped):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)

    if not rows:
        return None

    n_cols = max(len(r) for r in rows)

    # Column widths: first col is the "metric" label — give it more room
    if n_cols == 1:
        col_w = [avail_w]
    elif n_cols == 2:
        col_w = [avail_w * 0.44, avail_w * 0.56]
    elif n_cols == 3:
        col_w = [avail_w * 0.38, avail_w * 0.31, avail_w * 0.31]
    elif n_cols == 4:
        col_w = [avail_w * 0.34, avail_w * 0.19, avail_w * 0.19, avail_w * 0.28]
    else:
        first = avail_w * 0.30
        rest = (avail_w - first) / (n_cols - 1)
        col_w = [first] + [rest] * (n_cols - 1)

    table_data = []
    for r_idx, row in enumerate(rows):
        while len(row) < n_cols:
            row.append("")
        if r_idx == 0:
            cells = [Paragraph(inline_md(c), styles["th"]) for c in row]
        else:
            cells = []
            for c_idx, c in enumerate(row):
                bold = c_idx == 0 and bool(re.match(r"\*\*", c.strip()))
                st = styles["td_bold"] if bold else styles["td"]
                cells.append(Paragraph(inline_md(c), st))
        table_data.append(cells)

    ts = TableStyle(
        [
            # Header row
            ("BACKGROUND", (0, 0), (-1, 0), KIN_BLACK),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            # Grid
            ("GRID", (0, 0), (-1, -1), 0.4, KIN_BGREY),
            ("LINEBELOW", (0, 0), (-1, 0), 1.0, KIN_BLACK),
            # Padding
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]
    )
    # Alternating row shading
    for r_idx in range(1, len(table_data)):
        if r_idx % 2 == 0:
            ts.add("BACKGROUND", (0, r_idx), (-1, r_idx), KIN_LGREY)

    tbl = Table(
        table_data, colWidths=col_w, repeatRows=1, hAlign="LEFT", splitByRow=True
    )
    tbl.setStyle(ts)
    return tbl


# ══════════════════════════════════════════════════════════════════════════════
# MARKDOWN → FLOWABLES
# ══════════════════════════════════════════════════════════════════════════════
def _section_header(label, styles):
    """Section header paragraph + thin red rule, kept together."""
    para = Paragraph(label, styles["section"])
    rule = HRFlowable(
        width="100%", thickness=1.2, color=KIN_RED, spaceAfter=10, spaceBefore=0
    )
    return KeepTogether([para, rule])


def _subsection_header(text, styles):
    """Subsection header kept with following content to avoid orphans."""
    return Paragraph(text, styles["subsection"])


def md_to_story(md_text, styles, content_w):
    story = []
    lines = md_text.split("\n")
    i = 0

    while i < len(lines):
        line = lines[i]

        # ── H1 (council name + optional tag line) — skip ────────────────────
        if re.match(r"^# [^#]", line):
            i += 1
            # Skip a tags line like "#council #target #kent"
            if i < len(lines) and re.match(r"^#[a-z]", lines[i].strip()):
                i += 1
            continue

        # ── Blockquote → summary intro box ──────────────────────────────────
        if line.startswith("> "):
            parts = []
            while i < len(lines) and lines[i].startswith("> "):
                parts.append(lines[i][2:])
                i += 1
            text = " ".join(parts)
            # Strip wiki links before inline_md so they don't break anything
            text = re.sub(
                r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]",
                lambda m: m.group(2) or m.group(1),
                text,
            )
            text = inline_md(text)
            story.append(Spacer(1, 4))
            story.append(IntroBox(text, styles["intro"], content_w))
            story.append(Spacer(1, 14))
            continue

        # ── Horizontal rule ──────────────────────────────────────────────────
        if re.match(r"^-{3,}\s*$", line):
            story.append(Spacer(1, 6))
            story.append(
                HRFlowable(width="100%", thickness=0.4, color=KIN_BGREY, spaceAfter=6)
            )
            i += 1
            continue

        # ── H2 → Section header with red underline ──────────────────────────
        if re.match(r"^## ", line):
            raw = line[3:].strip()
            m = re.match(r"^(\d+)\.\s+(.+)$", raw)
            num, title = (m.group(1), m.group(2)) if m else ("", raw)
            prefix = f"SECTION {num}: " if num else ""
            label = prefix + title.upper()
            story.append(_section_header(label, styles))
            i += 1
            continue

        # ── H3 → Subsection header ───────────────────────────────────────────
        if re.match(r"^### ", line):
            raw = line[4:].strip()
            title = re.sub(r"^\d+\.\d+(\.\d+)?\s+", "", raw)  # strip "1.1 " / "1.1.1 "
            story.append(_subsection_header(inline_md(title), styles))
            i += 1
            continue

        # ── H4 → Sub-subsection header ───────────────────────────────────────
        if re.match(r"^#### ", line):
            story.append(
                Paragraph(inline_md(line[5:].strip()), styles["subsubsection"])
            )
            i += 1
            continue

        # ── Table ────────────────────────────────────────────────────────────
        if "|" in line:
            # Confirm next non-empty line is a separator
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^\s*\|?[\s\-:|]+\|", lines[j]):
                tbl_lines = []
                while i < len(lines) and "|" in lines[i]:
                    tbl_lines.append(lines[i])
                    i += 1
                tbl = build_table(tbl_lines, styles, content_w)
                if tbl:
                    story.append(tbl)
                    story.append(Spacer(1, 10))
                continue

        # ── Bullet list ──────────────────────────────────────────────────────
        if re.match(r"^\s*[-*]\s+\S", line):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+\S", lines[i]):
                item = re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()
                items.append(
                    Paragraph("\u2022\u2002" + inline_md(item), styles["bullet"])
                )
                i += 1
            story.extend(items)
            story.append(Spacer(1, 4))
            continue

        # ── Ordered list ─────────────────────────────────────────────────────
        if re.match(r"^\s*\d+\.\s+\S", line):
            while i < len(lines) and re.match(r"^\s*(\d+)\.\s+\S", lines[i]):
                m = re.match(r"^\s*(\d+)\.\s+(.*)", lines[i])
                num = m.group(1)
                item = m.group(2).strip()
                story.append(
                    Paragraph(f"{num}.\u2002{inline_md(item)}", styles["numbered"])
                )
                i += 1
            story.append(Spacer(1, 4))
            continue

        # ── Italic note / caveat line ─────────────────────────────────────────
        # Catches lines like: *Data not available.* or *Note: ...* [link](url)
        if (
            re.match(r"^\*[^*]", line.strip())
            and not re.match(r"^\*\*", line.strip())
            and not re.match(r"^\s*[-*]\s+", line)
        ):
            # Strip outer * if the whole line is wrapped in them
            text = line.strip()
            if text.endswith("*") and text.count("*") >= 2:
                text = text[1:-1]
            story.append(Paragraph(inline_md(text), styles["italic_note"]))
            i += 1
            continue

        # ── Empty line ───────────────────────────────────────────────────────
        if not line.strip():
            i += 1
            continue

        # ── Regular paragraph ────────────────────────────────────────────────
        para_lines = []
        while i < len(lines) and lines[i].strip():
            l = lines[i]
            # Stop at any structural element
            if (
                l.startswith("#")
                or l.startswith(">")
                or "|" in l
                or re.match(r"^\s*[-*]\s+\S", l)
                or re.match(r"^\s*\d+\.\s+\S", l)
                or re.match(r"^-{3,}\s*$", l)
                or re.match(r"^\*[^*]", l.strip())
            ):
                break
            para_lines.append(l.strip())
            i += 1

        if para_lines:
            text = " ".join(para_lines)
            text = re.sub(
                r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]",
                lambda m: m.group(2) or m.group(1),
                text,
            )
            text = inline_md(text)
            if text.strip():
                story.append(Paragraph(text, styles["body"]))

    return story


# ══════════════════════════════════════════════════════════════════════════════
# COVER PAGE DECORATION
# ══════════════════════════════════════════════════════════════════════════════
def draw_cover(canvas, doc):
    pass  # no decoration on the cover page


# ══════════════════════════════════════════════════════════════════════════════
# BODY PAGE HEADER / FOOTER
# ══════════════════════════════════════════════════════════════════════════════
def make_body_callback(council_name):
    def body_page(canvas, doc):
        canvas.saveState()

        # ── Header ────────────────────────────────────────────────────────
        y_hdr = PAGE_H - MT + 8 * mm
        canvas.setFont("KIN", 8)
        canvas.setFillColor(KIN_FOOTER)
        canvas.drawString(ML, y_hdr, council_name)

        # Thin red rule below header text
        canvas.setStrokeColor(KIN_RED)
        canvas.setLineWidth(0.8)
        canvas.line(ML, PAGE_H - MT + 4 * mm, PAGE_W - MR, PAGE_H - MT + 4 * mm)

        # ── Footer ────────────────────────────────────────────────────────
        canvas.setStrokeColor(KIN_BGREY)
        canvas.setLineWidth(0.4)
        canvas.line(ML, MB - 5 * mm, PAGE_W - MR, MB - 5 * mm)
        canvas.setFont("KIN", 7.5)
        canvas.setFillColor(KIN_FOOTER)
        canvas.drawString(
            ML,
            MB - 10 * mm,
            "\u00a9 2025 KIN  \u2022  Confidential Pre-Pack Information",
        )
        canvas.drawRightString(PAGE_W - MR, MB - 10 * mm, f"Page {doc.page}")

        canvas.restoreState()

    return body_page


# ══════════════════════════════════════════════════════════════════════════════
# CORE GENERATOR
# ══════════════════════════════════════════════════════════════════════════════
def generate_pdf(md_path, output_dir, styles):
    with open(md_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    # Council name from H1
    m = re.search(r"^# (.+)$", md_text, re.MULTILINE)
    council_name = (
        m.group(1).strip() if m else os.path.basename(md_path).replace(".md", "")
    )

    safe = re.sub(r"[^\w\s-]", "", council_name).strip().replace(" ", "-")
    out_path = os.path.join(output_dir, f"KIN-PrePack-{safe}.pdf")

    doc = BaseDocTemplate(
        out_path,
        pagesize=A4,
        leftMargin=ML,
        rightMargin=MR,
        topMargin=MT,
        bottomMargin=MB,
        title=f"KIN Pre-Pack: {council_name}",
        author="KIN Data Team",
        subject="Confidential Pre-Pack Information",
    )

    cover_frame = Frame(
        ML,
        MB,
        CONTENT_W,
        PAGE_H - MT - MB,
        id="cover",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    body_frame = Frame(
        ML,
        MB,
        CONTENT_W,
        PAGE_H - MT - MB,
        id="body",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )

    body_cb = make_body_callback(council_name)
    doc.addPageTemplates(
        [
            PageTemplate("cover", frames=[cover_frame], onPage=draw_cover),
            PageTemplate("body", frames=[body_frame], onPage=body_cb),
        ]
    )

    story = []

    # ── Cover page ────────────────────────────────────────────────────────────
    story.append(Spacer(1, 5.5 * cm))

    # KIN wordmark with heart-dot
    logo = KINLogo(content_width=CONTENT_W)
    story.append(logo)
    story.append(Spacer(1, 22))

    # Red divider
    story.append(HRFlowable(width="55%", thickness=1.5, color=KIN_RED, hAlign="CENTER"))
    story.append(Spacer(1, 18))

    # "PRE-PACK INFORMATION"
    story.append(Paragraph("PRE-PACK INFORMATION", styles["cover_prepack"]))
    story.append(Spacer(1, 8))

    # Council name
    story.append(Paragraph(council_name.upper(), styles["cover_council"]))

    # Thin grey divider
    story.append(
        HRFlowable(
            width="40%", thickness=0.5, color=KIN_BGREY, hAlign="CENTER", spaceAfter=14
        )
    )

    story.append(Paragraph("Created by KIN data team", styles["cover_byline"]))
    story.append(Paragraph("Confidential  \u2022  2025", styles["cover_byline"]))

    # Switch to body template
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())

    # ── Content ───────────────────────────────────────────────────────────────
    story.extend(md_to_story(md_text, styles, CONTENT_W))

    doc.build(story)
    return out_path


# ══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
def main():
    # Locate .md source files
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        md_files = [arg if os.path.isabs(arg) else os.path.join(WORKSPACE, arg)]
    else:
        md_files = sorted(glob.glob(os.path.join(WORKSPACE, "*.md")))
        # Exclude non-council support files
        exclude = ["Data Quality", "Kent Region"]
        md_files = [
            f for f in md_files if not any(e in os.path.basename(f) for e in exclude)
        ]

    if not md_files:
        print(f"\nNo .md files found in: {WORKSPACE}")
        print("Move the script to the folder containing your council .md files.\n")
        sys.exit(1)

    output_dir = os.path.join(WORKSPACE, "Pre-Pack PDFs")
    os.makedirs(output_dir, exist_ok=True)

    styles = make_styles()

    print(f"\nKIN Pre-Pack Generator")
    print(f"Source : {WORKSPACE}")
    print(f"Output : {output_dir}")
    print(f"Councils: {len(md_files)}\n")

    ok, errors = 0, []
    for md_path in md_files:
        name = os.path.basename(md_path)
        try:
            out = generate_pdf(md_path, output_dir, styles)
            print(f"  \u2713  {name}  \u2192  {os.path.basename(out)}")
            ok += 1
        except Exception as e:
            import traceback

            print(f"  \u2717  {name}")
            traceback.print_exc()
            errors.append((name, str(e)))

    print(f"\n{'─' * 56}")
    print(f"  {ok} succeeded  |  {len(errors)} failed")
    if errors:
        for name, err in errors:
            print(f"     {name}: {err}")
    print()


if __name__ == "__main__":
    main()
