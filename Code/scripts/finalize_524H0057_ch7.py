"""Update Section 7.3 of 524H0057_524H0069_524H0052.docx with concise 1-line
captions for all 17 live verification screenshots (8 existing + 9 PreviewFigures),
update List of Figures, and run a two-pass Word COM PDF export + PyMuPDF scan
to synchronize all TOC, List of Figures, and List of Tables page numbers.
"""

from __future__ import annotations

import copy
import io
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import docx
import fitz
import win32com.client
from PIL import Image as PILImage
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt


REPO_DIR = Path(r"c:\Users\Huy\Desktop\SE Final Report\Computer-Shop-Management")
DOC_PATH = REPO_DIR / "524H0057_524H0069_524H0052.docx"
PREVIEW_DIR = Path(r"c:\Users\Huy\Desktop\SE Final Report\PreviewFigures")

SEC_7_1_2_REPLACEMENTS = [
    (
        "Database",
        Path(
            r"C:\Users\Huy\.gemini\antigravity\brain\fa47158c-cf78-4092-8c9a-27d1ab665eea\.user_uploaded\media_1796184140897_d790c34c.jpg"
        ),
        "Figure 7.1: pgAdmin 4 View of 11 PostgreSQL Tables and Hardware Inventory Query Result",
    ),
    (
        "Source Code",
        Path(
            r"C:\Users\Huy\.gemini\antigravity\brain\fa47158c-cf78-4092-8c9a-27d1ab665eea\.user_uploaded\media_1796184138153_80118d8c.jpg"
        ),
        "Figure 7.2: VS Code MVC Project Structure and Backend Server Startup on PostgreSQL",
    ),
]

IMG_WIDTH_IN = 6.05
EMU_PER_INCH = 914400

EXISTING_CAPTIONS = [
    "Figure 7.3: Customer Storefront Catalog and Multi-Criteria Hardware Filtering (Module 2)",
    "Figure 7.4: Hardware Product Detail View with Numeric Quantity and Specs (Module 2 & 3)",
    "Figure 7.5: Interactive Shopping Cart with Real-Time Socket Compatibility Validation and Checkout (Module 3)",
    "Figure 7.6: Role-Based Login Modal with Demo Account Presets (Module 1)",
    "Figure 7.7: Customer Account Registration Form and Input Validation Modal (Module 1)",
    "Figure 7.8: Customer Order Tracking Portal for COD and Bank Transfer Orders (Module 3 & 4)",
    "Figure 7.9: Customer Order Detail Breakdown Modal with Line Items and Totals (Module 3 & 4)",
    "Figure 7.10: Staff Catalog Directory Displaying Product Prices and Stock Status Badges (Module 2 & 4)",
]

NEW_SCREENSHOTS = [
    (
        "image2.png",
        "Figure 7.11: Hardware Product Creation Modal with Dynamic Technical Specification Fields (Module 2)",
    ),
    (
        "image.png",
        "Figure 7.12: Add New SKU Variant Modal for Product Inventory Expansion (Module 2 & 4)",
    ),
    (
        "image3.png",
        "Figure 7.13: Inventory Management Dashboard and Automated Low-Stock Alert Feed (Module 4)",
    ),
    (
        "image4.png",
        "Figure 7.14: Batch Inward Stock Receipt Modal Prefilled with Low-Stock SKUs (Module 4)",
    ),
    (
        "image5.png",
        "Figure 7.15: Batch Inward Restock Modal with Searchable SKU Selection Dropdown (Module 4)",
    ),
    (
        "image6.png",
        "Figure 7.16: Order Fulfillment Pipeline with Unified COD and Bank Transfer Filters (Module 4)",
    ),
    (
        "image7.png",
        "Figure 7.17: Staff Order Inspection Modal and Fulfillment Status Management (Module 4)",
    ),
    (
        "image8.png",
        "Figure 7.18: Admin Revenue Analytics Dashboard and Tracked Session Conversion Rate (Module 1 & 4)",
    ),
    (
        "image9.png",
        "Figure 7.19: Admin Account Directory and RBAC Role Management Console (Module 1)",
    ),
]


def remove_paragraph(p) -> None:
    el = p._p
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def style_image_paragraph(p, target_width_in: float = IMG_WIDTH_IN) -> None:
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.left_indent = Pt(0)
    pf.right_indent = Pt(0)
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(4)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.0
    pf.keep_with_next = True

    # Normalize embedded image width while keeping exact original aspect ratio.
    new_cx = int(round(target_width_in * EMU_PER_INCH))
    for ext in p._p.findall(".//" + qn("wp:extent")):
        old_cx = int(ext.get("cx") or 0)
        old_cy = int(ext.get("cy") or 0)
        if old_cx > 0 and old_cy > 0 and old_cx != new_cx:
            new_cy = int(round(old_cy * new_cx / old_cx))
            ext.set("cx", str(new_cx))
            ext.set("cy", str(new_cy))
    for xfrm in p._p.findall(".//" + qn("a:xfrm")):
        # Remove accidental Word handle flips/rotations (e.g. flipV="1")
        for bad_attr in ("flipV", "flipH", "rot"):
            if bad_attr in xfrm.attrib:
                del xfrm.attrib[bad_attr]
        ext = xfrm.find(qn("a:ext"))
        if ext is not None:
            old_cx = int(ext.get("cx") or 0)
            old_cy = int(ext.get("cy") or 0)
            if old_cx > 0 and old_cy > 0 and old_cx != new_cx:
                new_cy = int(round(old_cy * new_cx / old_cx))
                ext.set("cx", str(new_cx))
                ext.set("cy", str(new_cy))


def format_caption_paragraph(p, text: str, doc) -> None:
    p.style = doc.styles["Caption"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.left_indent = Pt(0)
    pf.right_indent = Pt(0)
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(10)
    pf.line_spacing = 1.15
    pf.keep_with_next = False
    p.text = ""
    run = p.add_run(text)
    run.font.name = "Times New Roman"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(9.5)
    run.italic = True
    run.bold = False


def insert_paragraph_after(anchor_p, doc):
    new_p = OxmlElement("w:p")
    anchor_p._p.addnext(new_p)
    from docx.text.paragraph import Paragraph

    return Paragraph(new_p, anchor_p._parent)


def set_lof_entry(p, caption_text: str, page_str: str, template_pPr) -> None:
    pPr = p._p.pPr
    if pPr is not None:
        p._p.remove(pPr)
    cloned_pPr = copy.deepcopy(template_pPr)
    ind = cloned_pPr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        cloned_pPr.append(ind)
    ind.set(qn("w:left"), "86")
    ind.set(qn("w:right"), "480")
    p._p.insert(0, cloned_pPr)

    # Clear existing runs
    for r in list(p._p.findall(qn("w:r"))):
        p._p.remove(r)

    r1 = p.add_run(caption_text)
    _apply_8pt_tnr(r1)
    r2 = p.add_run(f"\t{page_str}")
    _apply_8pt_tnr(r2)


def _apply_8pt_tnr(run) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(8.0)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "Times New Roman")


def update_entry_page(p, new_page: str) -> bool:
    runs = p.runs
    if not runs:
        return False
    last_r = runs[-1]
    txt = last_r.text
    if "\t" in txt:
        prefix = txt.rsplit("\t", 1)[0]
        last_r.text = f"{prefix}\t{new_page}"
        return True
    if txt.strip().isdigit():
        last_r.text = str(new_page)
        return True
    full = p.text
    m = re.match(r"^(.*\t)(\d+)\s*$", full)
    if m:
        p.text = ""
        r1 = p.add_run(m.group(1).rstrip("\t"))
        r2 = p.add_run(f"\t{new_page}")
        return True
    return False


def ensure_right_indent_for_wrapped_lists(p) -> None:
    pPr = p._p.get_or_add_pPr()
    ind = pPr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        pPr.append(ind)
    if ind.get(qn("w:right")) is None:
        ind.set(qn("w:right"), "480")


def export_pdf_word_com(docx_path: Path, pdf_path: Path) -> int:
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    doc_com = None
    try:
        t0 = time.time()
        doc_com = word.Documents.Open(str(docx_path), ReadOnly=True)
        pages = doc_com.ComputeStatistics(2)
        doc_com.ExportAsFixedFormat(
            OutputFileName=str(pdf_path),
            ExportFormat=17,  # wdExportFormatPDF
            OpenAfterExport=False,
            OptimizeFor=0,
            CreateBookmarks=1,
        )
        print(f"Word COM open+export ({pages} pages) in {time.time() - t0:.2f}s -> {pdf_path.name}")
        return pages
    finally:
        if doc_com is not None:
            doc_com.Close(False)
        word.Quit()


def extract_pdf_pages(pdf_path: Path):
    pdf = fitz.open(str(pdf_path))
    try:
        pages_norm = []
        pages_lines = []
        for idx in range(len(pdf)):
            raw = pdf[idx].get_text("text")
            pages_norm.append(normalize_ws(raw))
            pages_lines.append([normalize_ws(line) for line in raw.splitlines() if line.strip()])
        return pages_norm, pages_lines
    finally:
        pdf.close()


def get_printed_page(pages_lines: list[list[str]], page_idx: int) -> int | str:
    """Return the actual page number printed at the top of a rendered PDF page."""
    lines = pages_lines[page_idx]
    if lines and lines[0].isdigit():
        return int(lines[0])
    # Fallback relative to Abstract = printed page 1 on PDF[5] (0-based idx 4)
    return page_idx - 3


def find_front_and_body_boundaries(pages_norm: list[str], pages_lines: list[list[str]]) -> tuple[int, int, int]:
    toc_idx = None
    lof_idx = None
    lot_idx = None
    for i, lines in enumerate(pages_lines):
        head_lines = lines[:3]
        if toc_idx is None and any(ln == "TABLE OF CONTENT" for ln in head_lines):
            toc_idx = i
        elif lof_idx is None and toc_idx is not None and any(ln == "LIST OF FIGURES" for ln in head_lines):
            lof_idx = i
        elif lot_idx is None and lof_idx is not None and any(ln == "LIST OF TABLES" for ln in head_lines):
            lot_idx = i

    if lof_idx is None or lot_idx is None:
        raise RuntimeError(f"Could not detect LOF/LOT heading pages (toc={toc_idx}, lof={lof_idx}, lot={lot_idx})")

    body_start_idx = None
    for i in range(lot_idx + 1, len(pages_norm)):
        if "CHAPTER 1." in pages_norm[i] or ("INTRODUCTION" in pages_norm[i] and "Purpose and Scope" in pages_norm[i]):
            body_start_idx = i
            break
    if body_start_idx is None:
        raise RuntimeError("Could not locate body Chapter 1 start page after LIST OF TABLES")

    return lof_idx, lot_idx, body_start_idx


def normalize_match_text(s: str) -> str:
    s = s.replace("–", "-").replace("—", "-").replace("−", "-")
    s = normalize_ws(s)
    return s


def find_heading_page(
    label: str,
    pages_norm: list[str],
    pages_lines: list[list[str]],
    lof_idx: int,
    lot_idx: int,
    start_idx: int,
) -> int | str | None:
    clean = normalize_match_text(label)
    if clean == "LIST OF FIGURES":
        return get_printed_page(pages_lines, lof_idx)
    if clean == "LIST OF TABLES":
        return get_printed_page(pages_lines, lot_idx)
    if clean == "REFERENCES":
        # Search from end backwards so we never match a passing reference word
        for i in range(len(pages_lines) - 1, start_idx - 1, -1):
            if any(line == "REFERENCES" or line.startswith("REFERENCES") for line in pages_lines[i]):
                return get_printed_page(pages_lines, i)

    # Strip leading numbering only as fallback; primary check looks for exact heading in body
    variants = [clean]
    if clean.startswith("CHAPTER "):
        m = re.match(r"^(CHAPTER\s+\d+\.)\s*(.+)$", clean)
        if m:
            variants.append(f"{m.group(1)} {m.group(2)}")
            variants.append(m.group(2))
    else:
        m = re.match(r"^(\d+(?:\.\d+)+)\s+(.+)$", clean)
        if m:
            variants.append(f"{m.group(1)} {m.group(2)}")
            variants.append(m.group(2))

    # First pass: strict heading match at line level or contiguous window
    for v in variants:
        for i in range(start_idx, len(pages_lines)):
            norm_page = normalize_match_text(pages_norm[i])
            if v in norm_page:
                if v == variants[-1] and len(variants) > 1:
                    if any(normalize_match_text(ln) == v or normalize_match_text(ln).endswith(v) for ln in pages_lines[i]):
                        return get_printed_page(pages_lines, i)
                else:
                    return get_printed_page(pages_lines, i)
    return None


def find_caption_page(
    entry_label: str, pages_norm: list[str], pages_lines: list[list[str]], start_idx: int
) -> int | str | None:
    clean = normalize_match_text(entry_label)
    m = re.match(r"^((?:Figure|Table)\s+[A-Za-z0-9.-]+)\s*:\s*(.+)$", clean)
    if not m:
        return None
    prefix, title = m.group(1), m.group(2)

    title_head = normalize_match_text(title[:40]).rstrip(".")
    for i in range(start_idx, len(pages_norm)):
        norm_p = normalize_match_text(pages_norm[i])
        if f"{prefix}:" in norm_p and title_head in norm_p:
            return get_printed_page(pages_lines, i)
        if f"{prefix} :" in norm_p and title_head in norm_p:
            return get_printed_page(pages_lines, i)

    for i in range(start_idx, len(pages_norm)):
        norm_p = normalize_match_text(pages_norm[i])
        if prefix in norm_p:
            if any(normalize_match_text(ln).startswith(prefix) for ln in pages_lines[i]):
                return get_printed_page(pages_lines, i)

    if len(title_head) >= 18:
        for i in range(start_idx, len(pages_lines)):
            for ln in pages_lines[i]:
                nln = normalize_match_text(ln)
                if title_head in nln and (nln.startswith("Figure ") or nln.startswith("Table ")):
                    return get_printed_page(pages_lines, i)
    return None


def update_section_7_1_and_7_2(doc) -> None:
    """Replace Figure 7.1 and Figure 7.2 screenshots and captions plus LOF entries."""
    lof_start = next(i for i, p in enumerate(doc.paragraphs) if p.text.strip() == "LIST OF FIGURES")
    lot_start = next(i for i, p in enumerate(doc.paragraphs) if i > lof_start and p.text.strip() == "LIST OF TABLES")

    for heading_text, img_path, caption_text in SEC_7_1_2_REPLACEMENTS:
        if not img_path.exists():
            continue
        h_idx = None
        for idx in range(lot_start + 1, len(doc.paragraphs)):
            p = doc.paragraphs[idx]
            if p.text.strip() == heading_text and p.style.name == "Heading 2":
                h_idx = idx
                break
        if h_idx is None:
            raise RuntimeError(f"Heading 2 {heading_text!r} not found")

        doc.paragraphs[h_idx].paragraph_format.keep_with_next = True
        img_p = doc.paragraphs[h_idx + 1]
        cap_p = doc.paragraphs[h_idx + 2]
        # Replace picture inside img_p cleanly (convert via Pillow PNG to bypass strict JFIF header checks)
        for r in list(img_p._p.findall(qn("w:r"))):
            img_p._p.remove(r)
        buf = io.BytesIO()
        with PILImage.open(img_path) as im:
            im.convert("RGB").save(buf, format="PNG")
        buf.seek(0)
        run = img_p.add_run()
        run.add_picture(buf, width=Inches(IMG_WIDTH_IN))
        style_image_paragraph(img_p, IMG_WIDTH_IN)
        format_caption_paragraph(cap_p, caption_text, doc)
        cap_p.paragraph_format.space_after = Pt(8)

        # Remove trailing empty spacer paragraphs between caption and the following Heading 2
        if h_idx + 3 < len(doc.paragraphs):
            next_p = doc.paragraphs[h_idx + 3]
            if not next_p.text.strip() and not next_p._p.findall(".//" + qn("a:blip")):
                remove_paragraph(next_p)

        # Refresh matching LOF entry
        prefix = caption_text.split(":", 1)[0] + ":"
        for p in doc.paragraphs[lof_start + 1 : lot_start]:
            if p.text.startswith(prefix):
                page_tail = p.text.rsplit("\t", 1)[-1].strip() if "\t" in p.text else "60"
                set_lof_entry(p, caption_text, page_tail, copy.deepcopy(p._p.pPr))
                break


def build_section_7_3_and_lof(doc_path: Path) -> None:
    doc = docx.Document(str(doc_path))
    update_section_7_1_and_7_2(doc)
    all_ch73_captions = EXISTING_CAPTIONS + [cap for _, cap in NEW_SCREENSHOTS]

    # Locate Heading 2 'Live Application Verification' and existing Figure 7.19
    h73_idx = None
    for idx, p in enumerate(doc.paragraphs):
        if p.text.strip() == "Live Application Verification" and p.style.name == "Heading 2":
            h73_idx = idx
            break
    if h73_idx is None:
        raise RuntimeError("Heading 2 'Live Application Verification' not found")

    if any(p.text.startswith("Figure 7.19:") for p in doc.paragraphs[h73_idx:]):
        cap_idx = 0
        for p in doc.paragraphs[h73_idx:]:
            if p._p.findall(".//" + qn("a:blip")):
                style_image_paragraph(p, IMG_WIDTH_IN)
            m = re.match(r"^Figure 7\.(\d+):", p.text)
            if m and 3 <= int(m.group(1)) <= 19 and cap_idx < len(all_ch73_captions):
                format_caption_paragraph(p, all_ch73_captions[cap_idx], doc)
                cap_idx += 1
        lof_start = next(i for i, p in enumerate(doc.paragraphs) if p.text.strip() == "LIST OF FIGURES")
        lot_start = next(i for i, p in enumerate(doc.paragraphs) if i > lof_start and p.text.strip() == "LIST OF TABLES")
        for p in doc.paragraphs[lof_start + 1 : lot_start]:
            m = re.match(r"^Figure 7\.(\d+):", p.text)
            if m and 3 <= int(m.group(1)) <= 19:
                c_i = int(m.group(1)) - 3
                page_tail = p.text.rsplit("\t", 1)[-1].strip() if "\t" in p.text else "65"
                set_lof_entry(p, all_ch73_captions[c_i], page_tail, copy.deepcopy(p._p.pPr))
        doc.save(str(doc_path))
        print(f"Idempotent refresh saved {cap_idx} body captions and LOF 7.3..7.19 entries.")
        return

    # Collect existing image paragraphs and empty spacer paragraphs between h73_idx and bookmarkStart/sdt
    iso_idx = None
    for idx in range(h73_idx + 1, len(doc.paragraphs)):
        if "ISO/IEC" in doc.paragraphs[idx].text:
            iso_idx = idx
            break
    if iso_idx is None:
        raise RuntimeError("Could not locate REFERENCES / ISO/IEC bibliography block")

    # Collect existing image paragraphs and empty spacer paragraphs between h73_idx and bookmarkStart/sdt
    body = doc._body._body
    h73_pos = list(body).index(doc.paragraphs[h73_idx]._p)
    sdt_pos = None
    for k in range(h73_pos + 1, len(body)):
        tag = body[k].tag.split("}")[-1]
        if tag in ("bookmarkStart", "sdt"):
            sdt_pos = k
            break
    if sdt_pos is None:
        raise RuntimeError("Could not locate <w:sdt> REFERENCES block")

    from docx.text.paragraph import Paragraph

    tail_paragraphs = [Paragraph(body[k], doc._body) for k in range(h73_pos + 1, sdt_pos) if body[k].tag.endswith("}p")]
    img_paragraphs = [p for p in tail_paragraphs if p._p.findall(".//" + qn("a:blip"))]
    empty_tail = [p for p in tail_paragraphs if not p._p.findall(".//" + qn("a:blip")) and not p.text.strip()]

    print(f"Found {len(img_paragraphs)} existing 7.3 images and {len(empty_tail)} trailing empty paragraphs")
    if len(img_paragraphs) != len(EXISTING_CAPTIONS):
        raise RuntimeError(f"Expected {len(EXISTING_CAPTIONS)} existing 7.3 images, got {len(img_paragraphs)}")

    # 1. Remove empty spacer paragraphs between h73 and bookmarkStart
    for ep in empty_tail:
        remove_paragraph(ep)

    # 2. Format existing 8 image paragraphs & insert concise Figure 7.3..7.10 captions after each
    last_caption_p = None
    for img_p, cap_text in zip(img_paragraphs, EXISTING_CAPTIONS):
        style_image_paragraph(img_p, IMG_WIDTH_IN)
        cap_p = insert_paragraph_after(img_p, doc)
        format_caption_paragraph(cap_p, cap_text, doc)
        last_caption_p = cap_p

    # 3. Insert the 9 PreviewFigures images + concise Figure 7.11..7.19 captions after Figure 7.10
    anchor = last_caption_p
    for fname, cap_text in NEW_SCREENSHOTS:
        img_file = PREVIEW_DIR / fname
        if not img_file.exists():
            raise FileNotFoundError(f"Missing preview screenshot: {img_file}")
        img_p = insert_paragraph_after(anchor, doc)
        run = img_p.add_run()
        run.add_picture(str(img_file), width=Inches(IMG_WIDTH_IN))
        style_image_paragraph(img_p, IMG_WIDTH_IN)

        cap_p = insert_paragraph_after(img_p, doc)
        format_caption_paragraph(cap_p, cap_text, doc)
        anchor = cap_p

    # Add a clean page break right after Figure 7.19 so REFERENCES starts cleanly on its own page
    pb_p = insert_paragraph_after(anchor, doc)
    pb_p.paragraph_format.space_before = Pt(0)
    pb_p.paragraph_format.space_after = Pt(0)
    pb_run = pb_p.add_run()
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    pb_run._r.append(br)

    # 4. Update LIST OF FIGURES entries: replace Figure 7.3 placeholder with 7.3..7.19
    lof_target = None
    for idx, p in enumerate(doc.paragraphs):
        if p.text.startswith("Figure 7.3:"):
            lof_target = p
            break
    if lof_target is None:
        raise RuntimeError("Could not find 'Figure 7.3:' entry inside LIST OF FIGURES")

    template_pPr = copy.deepcopy(lof_target._p.pPr)
    all_ch73_captions = EXISTING_CAPTIONS + [cap for _, cap in NEW_SCREENSHOTS]
    set_lof_entry(lof_target, all_ch73_captions[0], "65", template_pPr)

    prev_lof_p = lof_target
    for cap_text in all_ch73_captions[1:]:
        new_lof_p = insert_paragraph_after(prev_lof_p, doc)
        set_lof_entry(new_lof_p, cap_text, "65", template_pPr)
        prev_lof_p = new_lof_p

    doc.save(str(doc_path))
    print("Pass 1 saved Section 7.3 images/captions and LOF entries.")


def sync_all_front_matter_pages(doc_path: Path, pdf_path: Path) -> None:
    pages_norm, pages_lines = extract_pdf_pages(pdf_path)
    lof_idx, lot_idx, body_start_idx = find_front_and_body_boundaries(pages_norm, pages_lines)
    print(
        f"Detected PDF boundaries (printed pno): LOF={get_printed_page(pages_lines, lof_idx)}, "
        f"LOT={get_printed_page(pages_lines, lot_idx)}, "
        f"body_start={get_printed_page(pages_lines, body_start_idx)}, total_pdf_pages={len(pages_norm)}"
    )

    doc = docx.Document(str(doc_path))

    toc_start = next(i for i, p in enumerate(doc.paragraphs) if p.text.strip() == "TABLE OF CONTENT")
    lof_start = next(i for i, p in enumerate(doc.paragraphs) if i > toc_start and p.text.strip() == "LIST OF FIGURES")
    lot_start = next(i for i, p in enumerate(doc.paragraphs) if i > lof_start and p.text.strip() == "LIST OF TABLES")
    body_para_start = next(
        i for i, p in enumerate(doc.paragraphs) if i > lot_start and p.style.name == "Heading 1"
    )

    toc_updates = 0
    for i in range(toc_start + 1, lof_start):
        p = doc.paragraphs[i]
        raw = p.text.strip()
        if not raw:
            continue
        ensure_right_indent_for_wrapped_lists(p)
        label = re.sub(r"\t+\d+\s*$", "", raw).strip()
        pno = find_heading_page(label, pages_norm, pages_lines, lof_idx, lot_idx, body_start_idx)
        if pno is not None:
            if update_entry_page(p, str(pno)):
                toc_updates += 1
        else:
            print(f"  [WARN] TOC unmatched: {label!r}")

    lof_updates = 0
    for i in range(lof_start + 1, lot_start):
        p = doc.paragraphs[i]
        raw = p.text.strip()
        if not raw:
            continue
        ensure_right_indent_for_wrapped_lists(p)
        label = re.sub(r"\t+\d+\s*$", "", raw).strip()
        pno = find_caption_page(label, pages_norm, pages_lines, body_start_idx)
        if pno is not None:
            if update_entry_page(p, str(pno)):
                lof_updates += 1
        else:
            print(f"  [WARN] LOF unmatched: {label!r}")

    lot_updates = 0
    for i in range(lot_start + 1, body_para_start):
        p = doc.paragraphs[i]
        raw = p.text.strip()
        if not raw:
            continue
        ensure_right_indent_for_wrapped_lists(p)
        label = re.sub(r"\t+\d+\s*$", "", raw).strip()
        pno = find_caption_page(label, pages_norm, pages_lines, body_start_idx)
        if pno is not None:
            if update_entry_page(p, str(pno)):
                lot_updates += 1
        else:
            print(f"  [WARN] LOT unmatched: {label!r}")

    print(f"Updated page numbers -> TOC: {toc_updates}, LOF: {lof_updates}, LOT: {lot_updates}")
    doc.save(str(doc_path))


def main() -> None:
    if not DOC_PATH.exists():
        raise FileNotFoundError(DOC_PATH)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        backup = tmp / "backup.docx"
        shutil.copy2(DOC_PATH, backup)

        try:
            # Pass 1: Insert 7.3 captions, 9 PreviewFigures, and LOF entries
            build_section_7_3_and_lof(DOC_PATH)

            # Pass 2: Export PDF -> extract exact page numbers -> inject -> re-export PDF to verify
            pdf_pass1 = tmp / "pass1.pdf"
            export_pdf_word_com(DOC_PATH, pdf_pass1)
            sync_all_front_matter_pages(DOC_PATH, pdf_pass1)

            # Re-check stability in case page number changes shifted line wraps in TOC/LOF/LOT
            pdf_pass2 = tmp / "pass2.pdf"
            export_pdf_word_com(DOC_PATH, pdf_pass2)
            sync_all_front_matter_pages(DOC_PATH, pdf_pass2)
        except Exception:
            shutil.copy2(backup, DOC_PATH)
            raise


if __name__ == "__main__":
    main()
