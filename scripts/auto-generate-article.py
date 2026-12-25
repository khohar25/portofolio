"""Automatically generate a bilingual article via Gemini API (Vertex AI Express or AI Studio)
and publish it to khoharrohman.my.id (either directly via berita.json + build-news.py or via /api/publish).

Zero third-party dependencies (Python 3.12 stdlib only).
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WIB = timezone(timedelta(hours=7))
DEFAULT_MODEL = 'gemini-2.5-flash'
DEFAULT_API_URL = 'https://khoharrohman.my.id/api/publish'

CATEGORY_TRANSLATIONS = {
    'Hukum Tata Negara': 'Constitutional Law',
    'Sejarah & Budaya Jawa': 'Javanese Cultural History',
    'Cerita Fiksi': 'Short Fiction',
}


def today_wib_date() -> date:
    return datetime.now(WIB).date()


def today_wib() -> str:
    return today_wib_date().isoformat()


def build_gemini_endpoint(api_key: str, model: str = DEFAULT_MODEL) -> str:
    cleaned_model = model.strip() or DEFAULT_MODEL
    if api_key.strip().startswith('AQ.'):
        return f'https://aiplatform.googleapis.com/v1/publishers/google/models/{cleaned_model}:generateContent'
    return f'https://generativelanguage.googleapis.com/v1beta/models/{cleaned_model}:generateContent'


def resolve_rubric(kind_arg: str, category_arg: str, current_date: date) -> tuple[str, str, str]:
    kind_clean = (kind_arg or 'auto').strip().lower()
    cat_clean = (category_arg or '').strip()

    if kind_clean == 'auto' and not cat_clean:
        slot = current_date.toordinal() % 3
        if slot == 0:
            return ('nonfiksi', 'Hukum Tata Negara', 'Constitutional Law')
        if slot == 1:
            return ('nonfiksi', 'Sejarah & Budaya Jawa', 'Javanese Cultural History')
        return ('fiksi', 'Cerita Fiksi', 'Short Fiction')

    if kind_clean == 'auto':
        lower_cat = cat_clean.lower()
        kind_clean = 'fiksi' if 'fiksi' in lower_cat and 'nonfiksi' not in lower_cat else 'nonfiksi'

    if kind_clean not in ('nonfiksi', 'fiksi'):
        raise ValueError("Field 'kind' must be 'auto', 'nonfiksi', or 'fiksi'.")

    if not cat_clean:
        if kind_clean == 'fiksi':
            cat_clean = 'Cerita Fiksi'
        else:
            cat_clean = 'Hukum Tata Negara'

    cat_en = CATEGORY_TRANSLATIONS.get(cat_clean, '')
    return (kind_clean, cat_clean, cat_en)


def sanitize_dashes(text: str) -> str:
    if '\u2014' not in text and '\u2013' not in text:
        return text
    cleaned = re.sub(r'(\d)\s*[\u2014\u2013]\s*(\d)', r'\1-\2', text)
    cleaned = re.sub(r'\s+[\u2014\u2013]\s+', ', ', cleaned)
    cleaned = re.sub(r'[\u2014\u2013]', ' - ', cleaned)
    cleaned = re.sub(r',\s*,', ',', cleaned)
    return cleaned


def sanitize_value(value):
    if isinstance(value, str):
        return sanitize_dashes(value)
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    if isinstance(value, dict):
        return {k: sanitize_value(v) for k, v in value.items()}
    return value


def extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned, flags=re.I)
        cleaned = re.sub(r'\s*```$', '', cleaned)
    start = cleaned.find('{')
    end = cleaned.rfind('}')
    if start == -1 or end == -1 or end <= start:
        raise ValueError('Gemini response did not contain a valid JSON object.')
    return json.loads(cleaned[start:end + 1])


def extract_grounded_sources(response_data: dict) -> list[dict]:
    candidates = response_data.get('candidates') or []
    if not candidates:
        return []
    metadata = candidates[0].get('groundingMetadata') or {}
    chunks = metadata.get('groundingChunks') or []
    direct_sources: list[dict] = []
    redirect_sources: list[dict] = []
    seen: set[str] = set()

    for chunk in chunks:
        web = chunk.get('web') if isinstance(chunk, dict) else None
        if not isinstance(web, dict):
            continue
        uri = str(web.get('uri') or '').strip()
        title = str(web.get('title') or '').strip()
        if not uri.startswith(('https://', 'http://')) or not title:
            continue
        if uri in seen:
            continue
        seen.add(uri)
        entry = {'label': sanitize_dashes(title), 'url': uri}
        if 'vertexaisearch.cloud.google.com/grounding-api-redirect' in uri:
            redirect_sources.append(entry)
        else:
            direct_sources.append(entry)

    chosen = direct_sources if direct_sources else redirect_sources
    return chosen[:5]


def merge_sources(model_sources, grounded_sources: list[dict], kind: str) -> list[dict]:
    if kind == 'fiksi':
        return []
    merged: list[dict] = []
    seen_urls: set[str] = set()

    for src in (grounded_sources or []):
        url = str(src.get('url') or '').strip()
        label = str(src.get('label') or '').strip()
        if url.startswith(('https://', 'http://')) and label and url not in seen_urls:
            seen_urls.add(url)
            merged.append({'label': sanitize_dashes(label), 'url': url})

    if isinstance(model_sources, list):
        for src in model_sources:
            if not isinstance(src, dict):
                continue
            label = str(src.get('label') or '').strip()
            url = str(src.get('url') or '').strip()
            if not label:
                continue
            if url and not url.startswith(('https://', 'http://')):
                continue
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)
            item: dict = {'label': sanitize_dashes(label)}
            if url:
                item['url'] = url
            label_en = str(src.get('labelEn') or '').strip()
            if label_en:
                item['labelEn'] = sanitize_dashes(label_en)
            merged.append(item)

    return merged[:6]


def build_prompt(kind: str, category: str, category_en: str, topic: str, existing_items: list[dict], current_date: str) -> str:
    recent_titles = [
        f"- {item.get('title', '').strip()} (slug: {item.get('slug', '').strip()})"
        for item in existing_items[:40]
        if item.get('title')
    ]
    existing_block = '\n'.join(recent_titles) if recent_titles else '- (belum ada artikel)'
    topic_instruction = (
        f'Fokuskan tulisan pada topik spesifik berikut: "{topic.strip()}".'
        if topic and topic.strip()
        else 'Pilih satu topik segar, tajam, relevan, dan belum pernah dibahas pada daftar artikel yang sudah terbit.'
    )

    if kind == 'nonfiksi':
        style_guide = (
            'Tulis esai nonfiksi yang bernas, akurat, berimbang, dan mudah dibaca untuk publik Indonesia. '
            'Gunakan 6 sampai 9 blok isi yang terdiri dari paragraf analitis serta 2 sampai 3 subjudul (type: "heading"). '
            'Wajib bertumpu pada fakta hukum, regulasi, putusan resmi, atau sumber sejarah/budaya yang benar-benar ada. '
            'Jangan pernah mengarang nomor perkara, tanggal, kutipan undang-undang, atau URL palsu. '
            'Jika tidak yakin dengan URL persisnya, biarkan sources hanya berisi label sumber yang akurat atau gunakan hasil pencarian web.'
        )
    else:
        style_guide = (
            'Tulis cerita pendek fiksi sastra Indonesia yang hidup, atmosferik, dan berlatar tradisi/budaya Jawa atau Sunda. '
            'Gunakan 6 sampai 8 blok paragraf (tanpa subjudul atau boleh maksimal 1 subjudul bagian) dengan dialog alami, detail ruang/indrawi yang kuat, '
            'dan konflik manusiawi yang membekas. Pastikan jelas sebagai karya fiksi imajinatif. '
            'Kosongkan array "sources" menjadi [].'
        )

    cat_en_hint = category_en or 'terjemahan kategori bahasa Inggris yang alami'

    return (
        f'Anda adalah editor dan penulis utama untuk laman resmi khoharrohman.my.id (penulis: Khohar Muhamad Fatahurrohman). '
        f'Tanggal hari ini (WIB): {current_date}.\n\n'
        f'Tugas: Buat 1 artikel dwibahasa (Bahasa Indonesia + terjemahan Bahasa Inggris alami) untuk rubrik berikut:\n'
        f'- kind: "{kind}"\n'
        f'- category: "{category}"\n'
        f'- categoryEn: "{cat_en_hint}"\n'
        f'- {topic_instruction}\n\n'
        f'Aturan editorial wajib:\n'
        f'1. {style_guide}\n'
        f'2. DILARANG memakai tanda em-dash (karakter garis panjang) atau en-dash di seluruh teks (gunakan koma, titik, titik dua, atau tanda hubung biasa "-").\n'
        f'3. Hindari klise AI seperti "di era digital saat ini", "tidak bisa dipungkiri", "menarik untuk dicermati", "sebagai kesimpulan", "hal ini menjadi sorotan".\n'
        f'4. Jangan mengulangi judul atau sudut bahasan artikel yang sudah ada berikut ini:\n{existing_block}\n\n'
        f'Keluarkan HANYA 1 objek JSON valid tanpa teks pengantar dan tanpa markdown fence tambahan, dengan skema persis seperti ini:\n'
        '{\n'
        '  "slug": "slug-huruf-kecil-kebab-case",\n'
        f'  "kind": "{kind}",\n'
        f'  "category": "{category}",\n'
        f'  "categoryEn": "{cat_en_hint}",\n'
        '  "title": "Judul Bahasa Indonesia",\n'
        '  "titleEn": "English Title",\n'
        '  "excerpt": "Ringkasan 1 sampai 2 kalimat Bahasa Indonesia.",\n'
        '  "excerptEn": "Concise 1 to 2 sentence English summary.",\n'
        '  "sources": [\n'
        '    {"label": "Nama sumber resmi", "labelEn": "Official source name", "url": "https://..."}\n'
        '  ],\n'
        '  "paragraphs": [\n'
        '    {"type": "paragraph", "text": "Paragraf Bahasa Indonesia...", "textEn": "English paragraph..."},\n'
        '    {"type": "heading", "text": "Subjudul Indonesia", "textEn": "English Subheading"}\n'
        '  ]\n'
        '}'
    )


def _post_json(url: str, body: dict, headers: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode('utf-8')
        return json.loads(raw) if raw.strip() else {}


def call_gemini(api_key: str, model: str, prompt: str, kind: str) -> dict:
    endpoint = build_gemini_endpoint(api_key, model)
    headers = {
        'Content-Type': 'application/json',
        'x-goog-api-key': api_key.strip(),
    }
    base_body = {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {
            'temperature': 0.65 if kind == 'nonfiksi' else 0.85,
            'maxOutputTokens': 8192,
        },
    }

    if kind == 'nonfiksi':
        grounded_body = dict(base_body, tools=[{'google_search': {}}])
        try:
            return _post_json(endpoint, grounded_body, headers)
        except urllib.error.HTTPError as exc:
            if exc.code == 400:
                print('Warning: Google Search grounding rejected with HTTP 400; retrying without search tool.', file=sys.stderr)
                return _post_json(endpoint, base_body, headers)
            err_body = exc.read().decode('utf-8', errors='replace')[:400]
            raise RuntimeError(f'Gemini API failed with HTTP {exc.code}: {err_body}') from exc
    else:
        try:
            return _post_json(endpoint, base_body, headers)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode('utf-8', errors='replace')[:400]
            raise RuntimeError(f'Gemini API failed with HTTP {exc.code}: {err_body}') from exc


def extract_model_text(response_data: dict) -> str:
    candidates = response_data.get('candidates') or []
    if not candidates:
        raise ValueError('Gemini response contained no candidates.')
    parts = (candidates[0].get('content') or {}).get('parts') or []
    texts = [str(p.get('text') or '') for p in parts if isinstance(p, dict) and p.get('text') and not p.get('thought')]
    combined = '\n'.join(texts).strip()
    if not combined:
        raise ValueError('Gemini response contained empty text output.')
    return combined


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def ensure_unique_slug(base_slug: str, existing_slugs: set[str], date_str: str) -> str:
    if base_slug not in existing_slugs:
        return base_slug
    dated = f'{base_slug}-{date_str}'
    if dated not in existing_slugs:
        return dated
    counter = 2
    while f'{base_slug}-{counter}' in existing_slugs:
        counter += 1
    return f'{base_slug}-{counter}'


def generate_article(
    api_key: str,
    model: str = DEFAULT_MODEL,
    kind_arg: str = 'auto',
    category_arg: str = '',
    topic: str = '',
    root: Path = ROOT,
    current_date: date | None = None,
) -> dict:
    if not api_key or not api_key.strip():
        raise ValueError('GEMINI_API_KEY is required.')

    cur_date = current_date or today_wib_date()
    date_str = cur_date.isoformat()
    kind, category, category_en = resolve_rubric(kind_arg, category_arg, cur_date)

    berita_path = root / 'berita.json'
    berita_data = json.loads(berita_path.read_text(encoding='utf-8')) if berita_path.exists() else {'items': []}
    existing_items = berita_data.get('items') or []
    existing_slugs = {str(item.get('slug') or '') for item in existing_items}

    prompt = build_prompt(kind, category, category_en, topic, existing_items, date_str)
    raw_resp = call_gemini(api_key, model, prompt, kind)
    model_text = extract_model_text(raw_resp)
    article_raw = sanitize_value(extract_json_object(model_text))

    pub_mod = load_module('publish_from_payload', root / 'scripts' / 'publish-from-payload.py')
    raw_title = str(article_raw.get('title') or '').strip()
    if not raw_title:
        raise ValueError('Generated article is missing title.')

    base_slug = pub_mod.validate_slug(article_raw.get('slug'), raw_title)
    unique_slug = ensure_unique_slug(base_slug, existing_slugs, date_str)

    grounded_sources = extract_grounded_sources(raw_resp)
    merged_sources = merge_sources(article_raw.get('sources'), grounded_sources, kind)

    payload: dict = {
        'slug': unique_slug,
        'kind': kind,
        'category': category,
        'title': raw_title,
        'excerpt': str(article_raw.get('excerpt') or '').strip(),
        'publishedAt': date_str,
        'paragraphs': article_raw.get('paragraphs'),
        'upsert': False,
    }

    resolved_cat_en = category_en or str(article_raw.get('categoryEn') or '').strip()
    if resolved_cat_en:
        payload['categoryEn'] = resolved_cat_en
    if str(article_raw.get('titleEn') or '').strip():
        payload['titleEn'] = str(article_raw['titleEn']).strip()
    if str(article_raw.get('excerptEn') or '').strip():
        payload['excerptEn'] = str(article_raw['excerptEn']).strip()
    if merged_sources:
        payload['sources'] = merged_sources

    entry, _, _ = pub_mod.prepare_entry(payload, existing_item=None)
    return sanitize_value(entry)


def publish_via_api(entry: dict, api_url: str, article_api_key: str) -> dict:
    if not article_api_key or not article_api_key.strip():
        raise ValueError('ARTICLE_API_KEY is required when using --via-api.')
    headers = {
        'Content-Type': 'application/json',
        'X-API-Key': article_api_key.strip(),
        'User-Agent': 'khoharrohman-auto-generator',
    }
    return _post_json(api_url, entry, headers, timeout=60)


def publish_locally(entry: dict, root: Path) -> None:
    berita_path = root / 'berita.json'
    data = json.loads(berita_path.read_text(encoding='utf-8'))
    items = data.setdefault('items', [])
    if any(item.get('slug') == entry['slug'] for item in items):
        raise ValueError(f"Slug '{entry['slug']}' already exists in berita.json.")
    items.insert(0, entry)
    data['updatedAt'] = today_wib()
    berita_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    build_mod = load_module('build_news', root / 'scripts' / 'build-news.py')
    build_mod.build(root)


def main() -> int:
    parser = argparse.ArgumentParser(description='Generate and publish a bilingual article using Gemini API.')
    parser.add_argument('--kind', default=os.environ.get('INPUT_KIND') or 'auto', choices=['auto', 'nonfiksi', 'fiksi'])
    parser.add_argument('--category', default=os.environ.get('INPUT_CATEGORY') or '')
    parser.add_argument('--topic', default=os.environ.get('INPUT_TOPIC') or '')
    parser.add_argument('--model', default=os.environ.get('GEMINI_MODEL') or DEFAULT_MODEL)
    parser.add_argument('--dry-run', action='store_true', help='Validate and print generated JSON without saving or publishing')
    parser.add_argument('--via-api', action='store_true', help='Send generated article to POST /api/publish instead of writing locally')
    args = parser.parse_args()

    try:
        api_key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not api_key:
            raise ValueError('GEMINI_API_KEY environment variable is not set.')

        entry = generate_article(
            api_key=api_key,
            model=args.model,
            kind_arg=args.kind,
            category_arg=args.category,
            topic=args.topic,
            root=ROOT,
        )

        if args.dry_run:
            print(json.dumps(entry, indent=2, ensure_ascii=False))
            return 0

        if args.via_api:
            api_url = os.environ.get('PUBLISH_API_URL', DEFAULT_API_URL).strip() or DEFAULT_API_URL
            article_key = os.environ.get('ARTICLE_API_KEY', '').strip()
            result = publish_via_api(entry, api_url, article_key)
            print(f"Queued via API: {entry['slug']} -> {result.get('articleUrl', api_url)}")
            return 0

        publish_locally(entry, ROOT)
        print(f"Published '{entry['title']}' -> artikel/{entry['slug']}.html")
        return 0
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
