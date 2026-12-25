#!/usr/bin/env python3
"""
Build a 1:1 print-faithful flipbook PDF (naskah.pdf) and toc.json for CUKUP MENCATAT volumes:
- Exports the latest .docx manuscript via Microsoft Word (or uses a pre-exported raw PDF)
- Replaces page 1 with the full-bleed vector digital front cover (depan.pdf)
- Sets page 2 as a clean inside-front-cover blank page so printed folio 3..N stay 1:1 with PDF page 3..N
- Sets page N+1 as a clean inside-back-cover blank page and page N+2 (even!) as full-bleed back cover (belakang.pdf),
  ensuring StPageFlip (showCover: true) displays standalone hard Front Cover AND standalone hard Back Cover!
- Generates optimized cover WebP + JPG fallback (700x993) for the homepage shelf.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pymupdf
from PIL import Image


def convert_shelf_cover(cover_png: Path, out_webp: Path, out_jpg: Path) -> None:
    with Image.open(cover_png) as im:
        rgb = im.convert("RGB").resize((700, 993), Image.Resampling.LANCZOS)
        rgb.save(out_webp, format="WEBP", quality=88, method=6)
        rgb.save(out_jpg, format="JPEG", quality=86, optimize=True, progressive=True)


def extract_chapter_subtitles(docx_path: Path) -> dict[str, str]:
    """Read Heading1/Heading2 and their immediate subtitle paragraphs from the .docx."""
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    w_val = "{%s}val" % ns["w"]
    mapping: dict[str, str] = {}
    selingan_idx = 0

    with zipfile.ZipFile(docx_path) as zf:
        doc = ET.fromstring(zf.read("word/document.xml"))
        paras = doc.find("w:body", ns).findall("w:p", ns)
        for i, p in enumerate(paras):
            pPr = p.find("w:pPr", ns)
            style = None
            if pPr is not None:
                ps = pPr.find("w:pStyle", ns)
                if ps is not None:
                    style = ps.attrib.get(w_val)
            if style in ("Heading1", "Heading2"):
                head = "".join((t.text or "") for t in p.findall(".//w:t", ns)).strip()
                nxt = ""
                if i + 1 < len(paras):
                    nxt = "".join((t.text or "") for t in paras[i + 1].findall(".//w:t", ns)).strip()
                if head.upper() == "SELINGAN":
                    selingan_idx += 1
                    mapping[f"SELINGAN_{selingan_idx}"] = nxt
                else:
                    mapping[head.upper()] = nxt
    return mapping


def export_docx_via_word(docx_path: Path, out_pdf: Path) -> None:
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(docx_path), ReadOnly=True, AddToRecentFiles=False)
        doc.ExportAsFixedFormat(
            OutputFileName=str(out_pdf),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,
            Range=0,
            Item=0,
            IncludeDocProps=True,
            KeepIRM=True,
            CreateBookmarks=1,
        )
        doc.Close(False)
    finally:
        word.Quit()


def build_flipbook(
    docx_path: Path,
    front_pdf_path: Path,
    back_pdf_path: Path,
    cover_png_path: Path,
    slug: str,
    cover_name: str,
    title: str,
    subtitle: str,
    raw_pdf_override: Path | None = None,
) -> None:
    root_dir = Path(__file__).resolve().parent.parent
    book_dir = root_dir / "buku" / slug
    if book_dir.exists():
        shutil.rmtree(book_dir)
    book_dir.mkdir(parents=True, exist_ok=True)

    convert_shelf_cover(
        cover_png_path,
        root_dir / f"{cover_name}.webp",
        root_dir / f"{cover_name}.jpg",
    )

    tmp_dir = Path(tempfile.mkdtemp(prefix="flipbook_"))
    try:
        if raw_pdf_override and raw_pdf_override.exists():
            raw_pdf_path = raw_pdf_override
        else:
            raw_pdf_path = tmp_dir / "raw.pdf"
            export_docx_via_word(docx_path, raw_pdf_path)

        subtitles = extract_chapter_subtitles(docx_path)

        raw_doc = pymupdf.open(str(raw_pdf_path))
        front_doc = pymupdf.open(str(front_pdf_path))
        back_doc = pymupdf.open(str(back_pdf_path))

        page_rect = raw_doc[2].rect
        w, h = page_rect.width, page_rect.height

        raw_bookmarks = raw_doc.get_toc()
        # Locate last content page (Epilog Arsip) before trailing back-cover / dust-jacket pages in docx
        last_content_pdf_page = len(raw_doc)
        for idx in range(len(raw_doc) - 1, max(0, len(raw_doc) - 6), -1):
            txt = raw_doc[idx].get_text("text").strip()
            if "Dust Jacket" in txt or txt == str(idx + 1) or not txt:
                last_content_pdf_page = idx
            else:
                break
        # Note: idx above is 0-based; if p492 (idx 491) has EPILOG ARSIP and p493 (idx 492) is '493', last_content_pdf_page = 492 (1-based)
        # Verify explicitly:
        for p_1based in range(len(raw_doc), max(1, len(raw_doc) - 6), -1):
            txt = raw_doc[p_1based - 1].get_text("text").strip()
            if "Dust Jacket" in txt or txt == str(p_1based) or not txt:
                continue
            last_content_pdf_page = p_1based
            break

        out_doc = pymupdf.open()
        # Page 1: Full-bleed front cover
        out_doc.insert_pdf(front_doc, from_page=0, to_page=0)
        # Page 2: Clean inside-front-cover blank page
        out_doc.new_page(width=w, height=h)
        # Pages 3..last_content_pdf_page: Exact 1:1 interior pages from manuscript (0-based 2..last_content_pdf_page-1)
        out_doc.insert_pdf(raw_doc, from_page=2, to_page=last_content_pdf_page - 1)

        # Ensure standalone Back Cover lands on an EVEN total page count for StPageFlip (showCover: true)
        # Currently out_doc has last_content_pdf_page pages.
        # If we add 1 blank inside-back-cover page + 1 back cover, total becomes last_content_pdf_page + 2.
        # If last_content_pdf_page is even (e.g., 492), 492 + 2 = 494 (EVEN -> standalone hard Back Cover!).
        # If last_content_pdf_page is odd, adding 1 back cover directly makes it EVEN!
        if last_content_pdf_page % 2 == 0:
            out_doc.new_page(width=w, height=h)
        out_doc.insert_pdf(back_doc, from_page=0, to_page=0)

        total_pdf_pages = len(out_doc)
        out_doc.set_metadata(
            {
                "title": title,
                "author": "Khohar Muhamad Fatahurrohman",
                "subject": subtitle,
                "creator": "khoharrohman.my.id",
                "producer": "PyMuPDF",
            }
        )

        # Build TOC items & PDF outline
        toc_items: list[dict] = [
            {"group": "Pembuka", "title": "Sampul Depan", "bookPage": None, "pdfPage": 1},
            {"group": "Pembuka", "title": "Halaman Judul", "bookPage": 3, "pdfPage": 3},
            {"group": "Pembuka", "title": "Daftar Isi", "bookPage": 6, "pdfPage": 6},
        ]
        pdf_outline = [
            [1, "Sampul Depan", 1],
            [1, "Halaman Judul", 3],
            [1, "Daftar Isi", 6],
        ]

        current_group = "Pembuka"
        selingan_seen = 0
        for level, raw_label, pno in raw_bookmarks:
            key = raw_label.strip().upper()
            if key.startswith("PROLOG"):
                current_group = "Pembuka"
                toc_items.append(
                    {"group": current_group, "title": "Prolog Arsip", "bookPage": pno, "pdfPage": pno}
                )
                pdf_outline.append([1, "Prolog Arsip", pno])
            elif key.startswith("BAGIAN "):
                sub = subtitles.get(key, "")
                part_roman = key.replace("BAGIAN ", "").strip()
                current_group = f"BAGIAN {part_roman}: {sub}" if sub else f"BAGIAN {part_roman}"
                part_title = f"Bagian {part_roman} · {sub}" if sub else f"Bagian {part_roman}"
                toc_items.append(
                    {"group": current_group, "title": part_title, "bookPage": pno, "pdfPage": pno}
                )
                pdf_outline.append([1, part_title, pno])
            elif key.startswith("BAB "):
                num = key.split()[-1]
                sub = subtitles.get(key, "")
                ch_title = f"Bab {num}. {sub}" if sub else f"Bab {num}"
                toc_items.append(
                    {"group": current_group, "title": ch_title, "bookPage": pno, "pdfPage": pno}
                )
                pdf_outline.append([2, ch_title, pno])
            elif key == "SELINGAN":
                selingan_seen += 1
                sub = subtitles.get(f"SELINGAN_{selingan_seen}", f"Catatan Danu #{selingan_seen}")
                toc_items.append(
                    {"group": current_group, "title": sub, "bookPage": pno, "pdfPage": pno}
                )
                pdf_outline.append([2, sub, pno])
            elif key.startswith("EPILOG"):
                current_group = "Penutup"
                toc_items.append(
                    {"group": current_group, "title": "Epilog Arsip", "bookPage": pno, "pdfPage": pno}
                )
                pdf_outline.append([1, "Epilog Arsip", pno])

        toc_items.append(
            {"group": "Penutup", "title": "Sampul Belakang", "bookPage": None, "pdfPage": total_pdf_pages}
        )
        pdf_outline.append([1, "Sampul Belakang", total_pdf_pages])
        out_doc.set_toc(pdf_outline)

        out_pdf_file = book_dir / "naskah.pdf"
        out_doc.save(str(out_pdf_file), garbage=4, deflate=True, clean=True)
        out_doc.close()
        raw_doc.close()
        front_doc.close()
        back_doc.close()

        toc_payload = {
            "slug": slug,
            "title": title,
            "subtitle": subtitle,
            "totalPdfPages": total_pdf_pages,
            "totalBookPages": last_content_pdf_page,
            "pageOffset": 0,
            "items": toc_items,
        }
        toc_file = book_dir / "toc.json"
        toc_file.write_text(json.dumps(toc_payload, indent=2, ensure_ascii=False), encoding="utf-8")

        size_mb = out_pdf_file.stat().st_size / (1024 * 1024)
        print(
            f"Built {out_pdf_file} ({total_pdf_pages} PDF pages, {last_content_pdf_page} book pages, "
            f"{size_mb:.2f} MB) and {toc_file} ({len(toc_items)} TOC entries)"
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 1:1 flipbook PDF + toc.json from .docx and cover PDFs.")
    parser.add_argument("--docx", required=True, type=Path)
    parser.add_argument("--front-pdf", required=True, type=Path)
    parser.add_argument("--back-pdf", required=True, type=Path)
    parser.add_argument("--cover-png", required=True, type=Path)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--cover-name", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--subtitle", required=True)
    parser.add_argument("--raw-pdf", type=Path, default=None)
    args = parser.parse_args()

    build_flipbook(
        docx_path=args.docx,
        front_pdf_path=args.front_pdf,
        back_pdf_path=args.back_pdf,
        cover_png_path=args.cover_png,
        slug=args.slug,
        cover_name=args.cover_name,
        title=args.title,
        subtitle=args.subtitle,
        raw_pdf_override=args.raw_pdf,
    )


if __name__ == "__main__":
    main()
