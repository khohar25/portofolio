#!/usr/bin/env python3
"""
Import a Markdown novel manuscript + local illustrations folder into a fast,
native web e-book package:
- Lazy-loaded WebP chapter illustrations (buku/<slug>/media/fig-XXX.webp)
- Structured chapter manifest (buku/<slug>/book.json) preserving italics, bold,
  scene breaks, inline figures, Babak/part dividers, and archival/letter quotes.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from PIL import Image


INLINE_TOKEN_RE = re.compile(r"(\*\*[^*]+?\*\*|\*[^*]+?\*)")
IMG_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")
BABAK_RE = re.compile(r"^##\s+(BABAK\s+[IVXLC]+)\s*:\s*(.+?)\s*$", re.IGNORECASE)
BAB_RE = re.compile(r"^#\s+Bab\s+(\d+)\s*:\s*(.+?)\s*$", re.IGNORECASE)


def parse_inline_runs(text: str) -> list[list]:
    """Parse **bold** and *italic* into [[segment, flag], ...] (1=italic, 2=bold)."""
    runs: list[list] = []
    pos = 0
    for m in INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            plain = text[pos:m.start()]
            if plain:
                runs.append([plain, 0])
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            inner = tok[2:-2]
            if inner:
                runs.append([inner, 2])
        elif tok.startswith("*") and tok.endswith("*"):
            inner = tok[1:-1]
            if inner:
                runs.append([inner, 1])
        pos = m.end()
    if pos < len(text):
        tail = text[pos:]
        if tail:
            runs.append([tail, 0])

    merged: list[list] = []
    for seg, flag in runs:
        if merged and merged[-1][1] == flag:
            merged[-1][0] += seg
        else:
            merged.append([seg, flag])
    return merged


def make_paragraph_payload(text: str) -> dict:
    runs = parse_inline_runs(text.strip())
    if len(runs) == 1 and runs[0][1] == 0:
        return {"x": runs[0][0]}
    return {"r": runs}


def title_case_babak(raw: str) -> str:
    minor = {"di", "ke", "dari", "dan", "yang", "di", "pada", "dalam", "untuk"}
    words = raw.strip().lower().split()
    out = []
    for i, w in enumerate(words):
        if i > 0 and w in minor:
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def convert_figure(src_path: Path, dst_path: Path, max_width: int = 1088) -> tuple[int, int]:
    with Image.open(src_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if w > max_width:
            new_h = round(h * (max_width / w))
            rgb = rgb.resize((max_width, new_h), Image.Resampling.LANCZOS)
            w, h = rgb.size
        rgb.save(dst_path, format="WEBP", quality=82, method=5)
        return w, h


def convert_markdown_book(
    md_path: Path,
    slug: str,
    root_dir: Path,
    title: str,
    short_title: str,
    subtitle: str,
    author: str,
    pen_name: str,
    edition_label: str,
) -> Path:
    book_dir = root_dir / "buku" / slug
    media_dir = book_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    lines = md_path.read_text(encoding="utf-8").splitlines()
    base_dir = md_path.parent

    disclaimer = ""
    chapters: list[dict] = []
    current_chapter: dict | None = None
    current_group = "Babak I"
    pending_part: dict | None = None
    fig_counter = 0

    def flush_chapter() -> None:
        nonlocal current_chapter
        if not current_chapter:
            return
        words = 0
        for blk in current_chapter["blocks"]:
            if blk["t"] == "p":
                txt = blk.get("x") or "".join(s[0] for s in blk.get("r", []))
                words += len(txt.split())
            elif blk["t"] == "doc":
                for item in blk["lines"]:
                    txt = item.get("x") or "".join(s[0] for s in item.get("r", []))
                    words += len(txt.split())
        current_chapter["words"] = words
        current_chapter["readMinutes"] = max(1, round(words / 210))
        chapters.append(current_chapter)
        current_chapter = None

    i = 0
    total = len(lines)
    while i < total:
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue

        # Frontmatter disclaimer before first Babak/Bab
        if current_chapter is None and raw.startswith(">"):
            quote_lines = []
            while i < total and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            joined = " ".join(quote_lines).strip()
            if "fiksi" in joined.lower() and not disclaimer:
                disclaimer = joined
            continue

        # Babak heading
        m_babak = BABAK_RE.match(raw)
        if m_babak:
            flush_chapter()
            part_label = m_babak.group(1).upper()
            part_title = title_case_babak(m_babak.group(2))
            current_group = f"{part_label}: {part_title}"
            pending_part = {"label": part_label, "title": part_title}
            i += 1
            continue

        # Bab heading
        m_bab = BAB_RE.match(raw)
        if m_bab:
            flush_chapter()
            num_str = m_bab.group(1)
            ch_title = m_bab.group(2).strip()
            kicker = f"Bab {num_str}"
            current_chapter = {
                "id": f"bab-{num_str}",
                "group": current_group,
                "kicker": kicker,
                "title": ch_title,
                "tocTitle": f"{kicker}. {ch_title}",
                "blocks": [],
            }
            if pending_part is not None:
                current_chapter["part"] = pending_part
                pending_part = None
            i += 1
            continue

        # Skip pre-chapter frontmatter lines
        if current_chapter is None:
            i += 1
            continue

        # Scene break
        if raw == "* * *" or raw == "---":
            if current_chapter["blocks"] and current_chapter["blocks"][-1].get("t") != "hr":
                current_chapter["blocks"].append({"t": "hr"})
            i += 1
            continue

        # Image + optional italic caption on next line
        m_img = IMG_RE.match(raw)
        if m_img:
            alt_raw = m_img.group(1).strip()
            rel_img = m_img.group(2).strip()
            src_img = base_dir / rel_img
            cap = alt_raw

            # Check next non-empty line for italic caption duplicate
            j = i + 1
            while j < total and not lines[j].strip():
                j += 1
            if j < total:
                nxt = lines[j].strip()
                if nxt.startswith("*") and nxt.endswith("*") and not nxt.startswith("**") and nxt != "* * *":
                    cap_candidate = nxt[1:-1].strip()
                    if cap_candidate:
                        cap = cap_candidate
                        i = j

            fig_counter += 1
            fig_name = f"fig-{fig_counter:03d}.webp"
            fig_out = media_dir / fig_name
            w, h = convert_figure(src_img, fig_out)
            alt_text = cap if cap.lower().startswith("ilustrasi") else f"Ilustrasi: {cap}"
            current_chapter["blocks"].append({
                "t": "fig",
                "src": f"buku/{slug}/media/{fig_name}",
                "w": w,
                "h": h,
                "cap": cap,
                "alt": alt_text,
            })
            i += 1
            continue

        # Blockquote inside chapter -> archival document / letter block
        if raw.startswith(">"):
            doc_lines = []
            while i < total and lines[i].strip().startswith(">"):
                content = lines[i].strip().lstrip(">").strip()
                if content:
                    doc_lines.append(make_paragraph_payload(content))
                i += 1
            if doc_lines:
                current_chapter["blocks"].append({"t": "doc", "lines": doc_lines})
            continue

        # Regular narrative paragraph
        payload = make_paragraph_payload(raw)
        current_chapter["blocks"].append({"t": "p", **payload})
        i += 1

    flush_chapter()

    manifest = {
        "slug": slug,
        "series": "",
        "volumeLabel": edition_label,
        "title": title,
        "shortTitle": short_title,
        "subtitle": subtitle,
        "author": author,
        "penName": pen_name,
        "disclaimer": disclaimer,
        "epigraph": None,
        "totalChapters": len(chapters),
        "totalIllustrations": fig_counter,
        "totalWords": sum(c["words"] for c in chapters),
        "chapters": chapters,
    }

    out_json = book_dir / "book.json"
    out_json.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {out_json}: {len(chapters)} chapters, {fig_counter} figures, {manifest['totalWords']:,} words")
    return out_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert Markdown novel into native web e-book package.")
    parser.add_argument("--md", required=True, type=Path)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--root", default=Path("."), type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--short-title", default="")
    parser.add_argument("--subtitle", default="")
    parser.add_argument("--author", default="Khohar Muhamad Fatahurrohman")
    parser.add_argument("--pen-name", default="Khohar Rohman")
    parser.add_argument("--edition-label", default="Edisi Naskah Lengkap · 2026")
    args = parser.parse_args()

    convert_markdown_book(
        md_path=args.md,
        slug=args.slug,
        root_dir=args.root.resolve(),
        title=args.title,
        short_title=args.short_title or args.title,
        subtitle=args.subtitle,
        author=args.author,
        pen_name=args.pen_name,
        edition_label=args.edition_label,
    )


if __name__ == "__main__":
    main()
