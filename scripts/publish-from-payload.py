"""Publish or update an article from a JSON payload into berita.json and rebuild static pages.

Supports both GitHub Actions `repository_dispatch` (via PUBLISH_PAYLOAD env var)
and local / `workflow_dispatch` invocations (via --payload-file).
"""
from __future__ import annotations

import argparse
import base64
import binascii
from datetime import date, datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
WIB = timezone(timedelta(hours=7))
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {'webp', 'jpg', 'jpeg', 'png'}
SAFE_SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
ALLOWED_BLOCK_TYPES = {'paragraph', 'heading', 'image'}


def today_wib() -> str:
    return datetime.now(WIB).date().isoformat()


def slugify(text: str) -> str:
    s = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return s or f'artikel-{today_wib()}'


def validate_iso_date(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Field '{field_name}' must be a YYYY-MM-DD date string.")
    cleaned = value.strip()
    date.fromisoformat(cleaned)
    return cleaned


def validate_slug(raw_slug: str | None, title: str) -> str:
    if raw_slug is None or (isinstance(raw_slug, str) and not raw_slug.strip()):
        return slugify(title)
    if not isinstance(raw_slug, str):
        raise ValueError("Field 'slug' must be a string.")
    candidate = raw_slug.strip().lower()
    if '/' in candidate or '\\' in candidate or '..' in candidate:
        raise ValueError(f"Invalid slug '{raw_slug}': path separators or '..' are not allowed.")
    sanitized = re.sub(r'[^a-z0-9-]+', '-', candidate)
    sanitized = re.sub(r'-{2,}', '-', sanitized).strip('-')
    if not sanitized or not SAFE_SLUG_RE.match(sanitized):
        raise ValueError(f"Invalid slug '{raw_slug}': must contain lowercase letters, digits, or hyphens.")
    return sanitized


def parse_body_string(text: str) -> list:
    chunks = re.split(r'\r?\n\s*\r?\n', text.strip())
    blocks: list = []
    for chunk in chunks:
        cleaned = chunk.strip()
        if not cleaned:
            continue
        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        if lines and lines[0].startswith('## '):
            heading_text = lines[0][3:].strip()
            if heading_text:
                blocks.append({'type': 'heading', 'text': heading_text})
            rest = ' '.join(lines[1:]).strip()
            if rest:
                blocks.append(rest)
        else:
            blocks.append(' '.join(lines))
    return blocks


def normalize_blocks(raw_blocks: list, field_name: str) -> list:
    out: list = []
    for idx, block in enumerate(raw_blocks):
        if isinstance(block, str):
            text = block.strip()
            if not text:
                raise ValueError(f"Empty string in '{field_name}' at index {idx}.")
            out.append(text)
        elif isinstance(block, dict):
            btype = block.get('type')
            if btype not in ALLOWED_BLOCK_TYPES:
                raise ValueError(
                    f"Unsupported block type '{btype}' in '{field_name}' at index {idx}."
                )
            if btype in {'paragraph', 'heading'}:
                text = block.get('text')
                if not isinstance(text, str) or not text.strip():
                    raise ValueError(
                        f"Block '{btype}' in '{field_name}' at index {idx} needs non-empty 'text'."
                    )
                item: dict = {'type': btype, 'text': text.strip()}
                if block.get('textEn') is not None:
                    if not isinstance(block['textEn'], str) or not block['textEn'].strip():
                        raise ValueError(
                            f"Invalid 'textEn' in '{field_name}' at index {idx}."
                        )
                    item['textEn'] = block['textEn'].strip()
                out.append(item)
            else:
                src = block.get('src')
                alt = block.get('alt')
                if not isinstance(src, str) or not src.strip():
                    raise ValueError(f"Image block in '{field_name}' at index {idx} needs 'src'.")
                if not isinstance(alt, str) or not alt.strip():
                    raise ValueError(f"Image block in '{field_name}' at index {idx} needs 'alt'.")
                item = {'type': 'image', 'src': src.strip(), 'alt': alt.strip()}
                for opt_key in ('altEn', 'caption', 'captionEn'):
                    if block.get(opt_key) is not None and isinstance(block[opt_key], str):
                        val = block[opt_key].strip()
                        if val or opt_key in ('caption', 'captionEn'):
                            item[opt_key] = val
                out.append(item)
        else:
            raise ValueError(
                f"Entry in '{field_name}' at index {idx} must be a string or object."
            )
    return out


def validate_local_image_path(path_value: str) -> str:
    cleaned = path_value.strip().replace('\\', '/')
    if cleaned.startswith('/') or '..' in cleaned.split('/'):
        raise ValueError(f"Invalid image path '{path_value}': must be a relative path inside artikel/images/.")
    if not cleaned.startswith('artikel/images/'):
        raise ValueError(f"Invalid image path '{path_value}': must start with 'artikel/images/'.")
    return cleaned


def decode_base64_image(raw_b64: str, raw_ext: str | None) -> tuple[bytes, str]:
    if not isinstance(raw_b64, str) or not raw_b64.strip():
        raise ValueError("Field 'imageBase64' must be a non-empty base64 string.")
    data_str = raw_b64.strip()
    ext = (raw_ext or 'webp').strip().lower().lstrip('.')
    if data_str.startswith('data:'):
        match = re.match(r'^data:image/([a-zA-Z0-9+.-]+);base64,(.+)$', data_str, flags=re.S)
        if not match:
            raise ValueError("Invalid data URI format in 'imageBase64'.")
        mime_ext = match.group(1).lower()
        if mime_ext == 'jpeg':
            mime_ext = 'jpg'
        if raw_ext is None:
            ext = mime_ext
        data_str = match.group(2)
    if ext not in ALLOWED_IMAGE_EXTS:
        raise ValueError(f"Unsupported 'imageExt' '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTS))}.")
    try:
        image_bytes = base64.b64decode(data_str, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 encoding in 'imageBase64': {exc}") from exc
    if not image_bytes:
        raise ValueError("Decoded 'imageBase64' is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"Decoded image exceeds maximum allowed size of {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    return image_bytes, ext


def normalize_sources(raw_sources) -> list[dict]:
    if raw_sources is None:
        return []
    if not isinstance(raw_sources, list):
        raise ValueError("Field 'sources' must be a list of objects.")
    out: list[dict] = []
    for idx, src in enumerate(raw_sources):
        if not isinstance(src, dict):
            raise ValueError(f"Source entry at index {idx} must be an object.")
        label = src.get('label')
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"Source entry at index {idx} needs a non-empty 'label'.")
        item: dict = {'label': label.strip()}
        url = src.get('url')
        if url is not None:
            if not isinstance(url, str) or not url.strip().startswith(('https://', 'http://')):
                raise ValueError(f"Source entry at index {idx} has invalid 'url'.")
            item['url'] = url.strip()
        if src.get('labelEn') is not None:
            if not isinstance(src['labelEn'], str) or not src['labelEn'].strip():
                raise ValueError(f"Source entry at index {idx} has invalid 'labelEn'.")
            item['labelEn'] = src['labelEn'].strip()
        out.append(item)
    return out


def prepare_entry(payload: dict, existing_item: dict | None = None) -> tuple[dict, tuple[bytes, str] | None, bool]:
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object.")

    kind = str(payload.get('kind', '')).strip().lower()
    if kind not in {'nonfiksi', 'fiksi'}:
        raise ValueError("Field 'kind' is required and must be 'nonfiksi' or 'fiksi'.")

    category = payload.get('category')
    if not isinstance(category, str) or not category.strip():
        raise ValueError("Field 'category' is required and must be a non-empty string.")

    title = payload.get('title')
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Field 'title' is required and must be a non-empty string.")

    excerpt = payload.get('excerpt')
    if not isinstance(excerpt, str) or not excerpt.strip():
        raise ValueError("Field 'excerpt' is required and must be a non-empty string.")

    slug = validate_slug(payload.get('slug'), title.strip())
    upsert = payload.get('upsert', True)
    if not isinstance(upsert, bool):
        raise ValueError("Field 'upsert' must be a boolean.")

    if payload.get('paragraphs') is not None:
        raw_paragraphs = payload['paragraphs']
        if not isinstance(raw_paragraphs, list) or not raw_paragraphs:
            raise ValueError("Field 'paragraphs' must be a non-empty list.")
        paragraphs = normalize_blocks(raw_paragraphs, 'paragraphs')
    elif isinstance(payload.get('body'), str) and payload['body'].strip():
        paragraphs = parse_body_string(payload['body'])
        if not paragraphs:
            raise ValueError("Field 'body' did not yield any paragraphs.")
    else:
        raise ValueError("Either non-empty 'paragraphs' list or non-empty 'body' string is required.")

    paragraphs_en = None
    if payload.get('paragraphsEn') is not None:
        raw_en = payload['paragraphsEn']
        if not isinstance(raw_en, list) or len(raw_en) != len(paragraphs):
            raise ValueError(
                f"Field 'paragraphsEn' must be a list matching 'paragraphs' length ({len(paragraphs)})."
            )
        paragraphs_en = normalize_blocks(raw_en, 'paragraphsEn')
    elif isinstance(payload.get('bodyEn'), str) and payload['bodyEn'].strip():
        parsed_en = parse_body_string(payload['bodyEn'])
        if len(parsed_en) == len(paragraphs):
            paragraphs_en = parsed_en
        else:
            raise ValueError(
                f"Parsed 'bodyEn' has {len(parsed_en)} blocks, expected {len(paragraphs)} to match 'paragraphs'."
            )

    today = today_wib()
    if payload.get('publishedAt'):
        published_at = validate_iso_date(payload['publishedAt'], 'publishedAt')
    elif existing_item and existing_item.get('publishedAt'):
        published_at = existing_item['publishedAt']
    else:
        published_at = today

    updated_at = None
    if payload.get('updatedAt'):
        updated_at = validate_iso_date(payload['updatedAt'], 'updatedAt')
    elif existing_item is not None:
        updated_at = today

    entry: dict = {
        'slug': slug,
        'kind': kind,
        'category': category.strip(),
        'title': title.strip(),
        'publishedAt': published_at,
        'excerpt': excerpt.strip(),
    }
    if updated_at:
        entry['updatedAt'] = updated_at

    for key in ('categoryEn', 'titleEn', 'excerptEn'):
        val = payload.get(key)
        if val is not None:
            if not isinstance(val, str):
                raise ValueError(f"Field '{key}' must be a string.")
            if val.strip():
                entry[key] = val.strip()

    pending_image: tuple[bytes, str] | None = None
    if payload.get('imageBase64'):
        img_bytes, ext = decode_base64_image(payload['imageBase64'], payload.get('imageExt'))
        rel_path = f'artikel/images/{slug}.{ext}'
        pending_image = (img_bytes, ext)
        entry['image'] = rel_path
        alt_val = payload.get('imageAlt')
        entry['imageAlt'] = alt_val.strip() if isinstance(alt_val, str) and alt_val.strip() else title.strip()
    elif payload.get('image'):
        if not isinstance(payload['image'], str):
            raise ValueError("Field 'image' must be a string.")
        entry['image'] = validate_local_image_path(payload['image'])
        alt_val = payload.get('imageAlt')
        entry['imageAlt'] = alt_val.strip() if isinstance(alt_val, str) and alt_val.strip() else title.strip()

    for key in ('imageAltEn', 'imageCaption', 'imageCaptionEn'):
        val = payload.get(key)
        if val is not None:
            if not isinstance(val, str):
                raise ValueError(f"Field '{key}' must be a string.")
            if val.strip():
                entry[key] = val.strip()

    sources = normalize_sources(payload.get('sources'))
    if sources:
        entry['sources'] = sources

    entry['paragraphs'] = paragraphs
    if paragraphs_en is not None:
        entry['paragraphsEn'] = paragraphs_en

    return entry, pending_image, upsert


def load_payload(payload_file: Path | None) -> dict:
    if payload_file is not None:
        return json.loads(payload_file.read_text(encoding='utf-8'))
    raw_env = os.environ.get('PUBLISH_PAYLOAD', '').strip()
    if not raw_env:
        raise ValueError("No payload provided. Pass --payload-file or set PUBLISH_PAYLOAD env var.")
    return json.loads(raw_env)


def run_build(root: Path) -> None:
    spec = importlib.util.spec_from_file_location('build_news', root / 'scripts' / 'build-news.py')
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    mod.build(root)


def main() -> int:
    parser = argparse.ArgumentParser(description='Publish article from JSON payload to berita.json and rebuild site.')
    parser.add_argument('--payload-file', type=Path, default=None, help='Path to JSON payload file')
    parser.add_argument('--dry-run', action='store_true', help='Validate payload and print normalized JSON without writing files')
    args = parser.parse_args()

    try:
        payload = load_payload(args.payload_file)
        berita_path = ROOT / 'berita.json'
        data = json.loads(berita_path.read_text(encoding='utf-8'))
        items = data.setdefault('items', [])

        title_hint = payload.get('title', '') if isinstance(payload, dict) and isinstance(payload.get('title'), str) else ''
        slug_preview = validate_slug(payload.get('slug') if isinstance(payload, dict) else None, title_hint or 'draft')
        existing_idx = next((i for i, item in enumerate(items) if item.get('slug') == slug_preview), None)
        existing_item = items[existing_idx] if existing_idx is not None else None

        entry, pending_image, upsert = prepare_entry(payload, existing_item=existing_item)
        if existing_idx is not None and not upsert:
            raise ValueError(f"Slug '{entry['slug']}' already exists in berita.json and upsert is false.")

        if args.dry_run:
            preview = dict(entry)
            if pending_image is not None:
                preview['_imageBytes'] = len(pending_image[0])
            print(json.dumps(preview, indent=2, ensure_ascii=False))
            return 0

        if pending_image is not None:
            img_bytes, ext = pending_image
            img_dir = ROOT / 'artikel' / 'images'
            img_dir.mkdir(parents=True, exist_ok=True)
            out_img = img_dir / f"{entry['slug']}.{ext}"
            out_img.write_bytes(img_bytes)

        if existing_idx is not None:
            items[existing_idx] = entry
            action = 'Updated'
        else:
            items.insert(0, entry)
            action = 'Published'

        data['updatedAt'] = today_wib()
        berita_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        run_build(ROOT)
        print(f"{action} slug '{entry['slug']}' -> artikel/{entry['slug']}.html")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
