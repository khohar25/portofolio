"""Automatically generate a bilingual article via Gemini API (Vertex AI Express or AI Studio)
with strict model floor (Carbon/Neon/Helium/Hydrogen, never Flash), mandatory Google Search
grounding, live HTTP source verification, and a 2nd-stage fact-check audit pass for nonfiction.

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
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WIB = timezone(timedelta(hours=7))

ALLOWED_MODELS = (
    'gemini-4-carbon',
    'gemini-4-neon',
    'gemini-helium',
    'gemini-4-hydrogen',
)
DEFAULT_MODEL = 'gemini-4-neon'
DEFAULT_MIN_SOURCES = 2
DEFAULT_API_URL = 'https://khoharrohman.my.id/api/publish'

MODEL_FALLBACK_CHAINS = {
    'gemini-4-carbon': ['gemini-4-carbon', 'gemini-4-neon', 'gemini-helium', 'gemini-4-hydrogen'],
    'gemini-4-neon': ['gemini-4-neon', 'gemini-helium', 'gemini-4-hydrogen'],
    'gemini-helium': ['gemini-helium', 'gemini-4-hydrogen'],
    'gemini-4-hydrogen': ['gemini-4-hydrogen'],
}

CATEGORY_TRANSLATIONS = {
    'Hukum Tata Negara': 'Constitutional Law',
    'Sejarah & Budaya Jawa': 'Javanese Cultural History',
    'Cerita Fiksi': 'Short Fiction',
}

CREDIBLE_DOMAINS = (
    'mkri.id',
    'peraturan.bpk.go.id',
    'jdih.',
    'dpr.go.id',
    'mahkamahagung.go.id',
    'kpu.go.id',
    'bawaslu.go.id',
    'setneg.go.id',
    'setkab.go.id',
    '.go.id',
    '.ac.id',
    '.edu',
    'hukumonline.com',
    'kompas.com',
    'tempo.co',
    'antaranews.com',
    'cnnindonesia.com',
    'bbc.com',
    'britannica.com',
    'wikipedia.org',
)

VERIFY_USER_AGENT = 'Mozilla/5.0 (compatible; khoharrohman-factcheck/1.0; +https://khoharrohman.my.id)'


def today_wib_date() -> date:
    return datetime.now(WIB).date()


def today_wib() -> str:
    return today_wib_date().isoformat()


def build_model_chain(requested_model: str) -> list[str]:
    model = (requested_model or DEFAULT_MODEL).strip().lower()
    if model not in MODEL_FALLBACK_CHAINS:
        allowed = ', '.join(ALLOWED_MODELS)
        raise ValueError(
            f"Model '{requested_model}' is not allowed. "
            f"Only high-tier models are permitted (never Flash): {allowed}."
        )
    return list(MODEL_FALLBACK_CHAINS[model])


def build_gemini_endpoint(api_key: str, model: str = DEFAULT_MODEL) -> str:
    cleaned_model = model.strip() or DEFAULT_MODEL
    if api_key.strip().startswith('AQ.'):
        return f'https://aiplatform.googleapis.com/v1/publishers/google/models/{cleaned_model}:generateContent'
    return f'https://generativelanguage.googleapis.com/v1beta/models/{cleaned_model}:generateContent'


def resolve_rubric(kind_arg: str, category_arg: str, current_date: date, slot_offset: int = 0) -> tuple[str, str, str]:
    kind_clean = (kind_arg or 'auto').strip().lower()
    cat_clean = (category_arg or '').strip()

    if kind_clean == 'auto' and not cat_clean:
        slot = (current_date.toordinal() + int(slot_offset)) % 3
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
        cat_clean = 'Cerita Fiksi' if kind_clean == 'fiksi' else 'Hukum Tata Negara'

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


def extract_raw_grounded_chunks(response_data: dict) -> list[dict]:
    candidates = response_data.get('candidates') or []
    if not candidates:
        return []
    metadata = candidates[0].get('groundingMetadata') or {}
    chunks = metadata.get('groundingChunks') or []
    out: list[dict] = []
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
        out.append({'label': sanitize_dashes(title), 'url': uri})
    return out


def source_credibility_rank(url: str) -> int:
    try:
        host = (urllib.parse.urlparse(url).hostname or '').lower()
    except ValueError:
        return len(CREDIBLE_DOMAINS) + 1
    for idx, pattern in enumerate(CREDIBLE_DOMAINS):
        if pattern.startswith('.'):
            if host.endswith(pattern):
                return idx
        elif host == pattern or host.endswith('.' + pattern) or pattern in host:
            return idx
    return len(CREDIBLE_DOMAINS)


def normalize_url_key(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(url.strip())
        path = parsed.path.rstrip('/')
        return urllib.parse.urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, '', parsed.query, ''))
    except ValueError:
        return url.strip()


def verify_source_url(url: str, timeout: int = 12) -> tuple[bool, str]:
    """Check that a grounded URL resolves and responds with HTTP 200..399.
    Returns (is_live, final_url).
    """
    if not url.startswith(('https://', 'http://')):
        return (False, '')

    for method, extra_headers in (
        ('HEAD', {}),
        ('GET', {'Range': 'bytes=0-1023'}),
    ):
        headers = {'User-Agent': VERIFY_USER_AGENT, **extra_headers}
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, 'status', None)
                if status is None and hasattr(resp, 'getcode'):
                    status = resp.getcode()
                final_url = resp.geturl() if hasattr(resp, 'geturl') else url
                if status is not None and 200 <= int(status) < 400 and final_url.startswith(('https://', 'http://')):
                    return (True, final_url)
                return (False, '')
        except urllib.error.HTTPError as exc:
            if method == 'HEAD' and exc.code in (403, 405, 501):
                continue
            return (False, '')
        except Exception:
            if method == 'HEAD':
                continue
            return (False, '')
    return (False, '')


def collect_verified_grounded_sources(raw_chunks: list[dict], max_sources: int = 6) -> list[dict]:
    """Only keep live verified URLs that came directly from Google Search grounding metadata.
    Never accepts raw URLs fabricated by the model text.
    """
    verified: list[dict] = []
    seen_final: set[str] = set()

    for chunk in raw_chunks:
        label = str(chunk.get('label') or '').strip()
        raw_url = str(chunk.get('url') or '').strip()
        if not label or not raw_url:
            continue
        is_live, final_url = verify_source_url(raw_url)
        if not is_live or not final_url:
            continue
        if 'vertexaisearch.cloud.google.com/grounding-api-redirect' in final_url:
            # Keep only if we have no resolved non-redirect URL; still HTTP 200..399
            norm_key = normalize_url_key(final_url)
        else:
            norm_key = normalize_url_key(final_url)
        if norm_key in seen_final:
            continue
        seen_final.add(norm_key)
        verified.append({'label': sanitize_dashes(label), 'url': final_url})

    verified.sort(key=lambda item: (
        1 if 'vertexaisearch.cloud.google.com/grounding-api-redirect' in item['url'] else 0,
        source_credibility_rank(item['url']),
    ))
    return verified[:max_sources]


def _post_json(url: str, body: dict, headers: dict, timeout: int = 150) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode('utf-8')
        return json.loads(raw) if raw.strip() else {}


def call_gemini_with_fallback(
    api_key: str,
    model_chain: list[str],
    prompt: str,
    kind: str,
    temperature: float,
    require_grounding: bool = True,
) -> tuple[dict, str]:
    headers = {
        'Content-Type': 'application/json',
        'x-goog-api-key': api_key.strip(),
    }
    body: dict = {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {
            'temperature': temperature,
            'maxOutputTokens': 8192,
        },
    }
    if kind == 'nonfiksi' and require_grounding:
        body['tools'] = [{'google_search': {}}]

    failures: list[str] = []
    for model in model_chain:
        endpoint = build_gemini_endpoint(api_key, model)
        try:
            resp = _post_json(endpoint, body, headers)
            return (resp, model)
        except urllib.error.HTTPError as exc:
            status = exc.code
            if status in (400, 403, 404, 429):
                print(
                    f"Model '{model}' unavailable (HTTP {status}); trying next model in allowed chain.",
                    file=sys.stderr,
                )
                failures.append(f'{model}:HTTP {status}')
                continue
            err_body = exc.read().decode('utf-8', errors='replace')[:300]
            raise RuntimeError(f"Gemini API failed on '{model}' with HTTP {status}: {err_body}") from exc
        except Exception as exc:
            print(f"Model '{model}' request failed ({type(exc).__name__}); trying next model.", file=sys.stderr)
            failures.append(f'{model}:{type(exc).__name__}')
            continue

    raise RuntimeError(
        'All allowed Gemini models failed (refusing to fall back to Flash): ' + ', '.join(failures)
    )


def extract_model_text(response_data: dict) -> str:
    candidates = response_data.get('candidates') or []
    if not candidates:
        raise ValueError('Gemini response contained no candidates.')
    parts = (candidates[0].get('content') or {}).get('parts') or []
    texts = [
        str(p.get('text') or '')
        for p in parts
        if isinstance(p, dict) and p.get('text') and not p.get('thought')
    ]
    combined = '\n'.join(texts).strip()
    if not combined:
        raise ValueError('Gemini response contained empty text output.')
    return combined


def build_prompt(kind: str, category: str, category_en: str, topic: str, existing_items: list[dict], current_date: str) -> str:
    recent_titles = [
        f"- {item.get('title', '').strip()} (slug: {item.get('slug', '').strip()})"
        for item in existing_items[:80]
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
            'WAJIB hanya menuliskan fakta, nomor UU/pasal, nomor putusan pengadilan, tanggal, dan nama tokoh yang terverifikasi '
            'melalui hasil pencarian Google Search. Jika suatu detail angka/tanggal tidak pasti, jangan menebak dan jangan ditulis. '
            'Prioritaskan sumber resmi (.go.id, mkri.id, peraturan.bpk.go.id, .ac.id) dan media kredibel.'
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
        '  "sources": [],\n'
        '  "paragraphs": [\n'
        '    {"type": "paragraph", "text": "Paragraf Bahasa Indonesia...", "textEn": "English paragraph..."},\n'
        '    {"type": "heading", "text": "Subjudul Indonesia", "textEn": "English Subheading"}\n'
        '  ]\n'
        '}'
    )


def build_factcheck_prompt(draft: dict, verified_sources: list[dict], current_date: str) -> str:
    sources_text = '\n'.join(f"- {s['label']} ({s['url']})" for s in verified_sources)
    draft_json = json.dumps(draft, indent=2, ensure_ascii=False)
    return (
        f'Anda adalah editor pemeriksa fakta independen (fact-checker) untuk khoharrohman.my.id. Tanggal: {current_date}.\n\n'
        f'Daftar sumber terverifikasi dari Google Search (satu-satunya sumber resmi yang diakui):\n{sources_text}\n\n'
        f'Draf artikel yang harus diaudit:\n{draft_json}\n\n'
        'Tugas audit:\n'
        '1. Periksa SETIAP nomor undang-undang, nomor pasal, nomor putusan pengadilan, tanggal, nama tokoh, nama lembaga, dan angka statistik '
        'menggunakan pencarian Google Search dan daftar sumber terverifikasi di atas.\n'
        '2. Jika ada klaim/nomor/tanggal yang salah atau tidak dapat diverifikasi, perbaiki atau hapus/lunakkan klaim itu di `revisedArticle`, '
        'lalu catat ringkas di `corrections`.\n'
        '3. Jika draf memuat fabrikasi berat atau tidak didukung sumber terverifikasi, set `approved: false` dan `confidence: "low"`.\n'
        '4. DILARANG menggunakan tanda em-dash atau en-dash.\n'
        '5. Jangan menambahkan URL baru buatan sendiri ke `sources` (biarkan sistem memakai daftar sumber terverifikasi).\n\n'
        'Keluarkan HANYA 1 objek JSON valid dengan skema persis:\n'
        '{\n'
        '  "approved": true,\n'
        '  "confidence": "high",\n'
        '  "corrections": ["..."],\n'
        '  "warnings": ["..."],\n'
        '  "revisedArticle": { ... objek artikel lengkap sesuai skema draf ... }\n'
        '}'
    )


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


def audit_nonfiksi_draft(
    api_key: str,
    model_used: str,
    model_chain: list[str],
    draft_payload: dict,
    verified_sources: list[dict],
    current_date: str,
) -> tuple[dict, dict]:
    ordered_audit_chain = [model_used] + [m for m in model_chain if m != model_used]
    audit_prompt = build_factcheck_prompt(draft_payload, verified_sources, current_date)
    audit_resp, audit_model = call_gemini_with_fallback(
        api_key=api_key,
        model_chain=ordered_audit_chain,
        prompt=audit_prompt,
        kind='nonfiksi',
        temperature=0.2,
        require_grounding=True,
    )
    audit_json = sanitize_value(extract_json_object(extract_model_text(audit_resp)))
    approved = bool(audit_json.get('approved', False))
    confidence = str(audit_json.get('confidence') or 'low').strip().lower()
    corrections = [str(c).strip() for c in (audit_json.get('corrections') or []) if str(c).strip()]
    warnings = [str(w).strip() for w in (audit_json.get('warnings') or []) if str(w).strip()]

    if not approved or confidence == 'low':
        reason = '; '.join(warnings or corrections) or 'confidence low or rejected by fact-check pass'
        raise RuntimeError(f'Fact-check audit rejected draft ({confidence}): {reason}')

    revised = audit_json.get('revisedArticle')
    if not isinstance(revised, dict) or not revised.get('title') or not revised.get('paragraphs'):
        raise RuntimeError('Fact-check audit returned an invalid revisedArticle payload.')

    audit_info = {
        'auditModelUsed': audit_model,
        'confidence': confidence,
        'corrections': corrections,
        'warnings': warnings,
    }
    return (sanitize_value(revised), audit_info)


def build_revision_prompt(existing_article: dict, revision_notes: str, current_date: str) -> str:
    article_json = json.dumps(existing_article, indent=2, ensure_ascii=False)
    kind = existing_article.get('kind', 'nonfiksi')
    if kind == 'nonfiksi':
        grounding_rule = (
            'WAJIB hanya menuliskan fakta, nomor UU/pasal, nomor putusan, tanggal, dan nama tokoh yang terverifikasi '
            'melalui pencarian Google Search dan sumber resmi. Jangan menambahkan URL palsu ke `sources`.'
        )
    else:
        grounding_rule = 'Pertahankan sebagai karya fiksi sastra imajinatif berlatar Jawa/Sunda dan biarkan `sources` kosong ([]).'

    return (
        f'Anda adalah editor dan penulis utama untuk laman resmi khoharrohman.my.id. Tanggal: {current_date}.\n\n'
        f'Berikut draf artikel saat ini yang diminta untuk direvisi oleh penulis:\n{article_json}\n\n'
        f'CATATAN REVISI DARI PENULIS (WAJIB diikuti dengan tepat):\n"{revision_notes.strip()}"\n\n'
        f'Aturan revisi wajib:\n'
        f'1. Terapkan semua arahan revisi penulis secara menyeluruh sambil menjaga keselarasan dwibahasa (Bahasa Indonesia + Bahasa Inggris).\n'
        f'2. {grounding_rule}\n'
        f'3. Pertahankan nilai `slug`, `kind`, dan `category` yang sama.\n'
        f'4. DILARANG memakai tanda em-dash atau en-dash di seluruh teks (gunakan koma, titik, titik dua, atau tanda hubung biasa "-").\n'
        f'5. Hindari klise AI seperti "di era digital saat ini", "tidak bisa dipungkiri", "menarik untuk dicermati", "sebagai kesimpulan".\n\n'
        'Keluarkan HANYA 1 objek JSON valid tanpa teks pengantar dan tanpa markdown fence tambahan, dengan skema persis sama seperti draf di atas.'
    )


def revise_article_with_report(
    api_key: str,
    model: str,
    existing_article: dict,
    revision_notes: str,
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
) -> tuple[dict, dict]:
    if not api_key or not api_key.strip():
        raise ValueError('GEMINI_API_KEY is required.')
    if not revision_notes or not revision_notes.strip():
        raise ValueError('Revision notes are required.')

    model_chain = build_model_chain(model)
    cur_date = current_date or today_wib_date()
    date_str = cur_date.isoformat()

    kind = str(existing_article.get('kind') or 'nonfiksi').strip().lower()
    if kind not in ('nonfiksi', 'fiksi'):
        raise ValueError("Existing draft 'kind' must be 'nonfiksi' or 'fiksi'.")
    category = str(existing_article.get('category') or ('Cerita Fiksi' if kind == 'fiksi' else 'Hukum Tata Negara')).strip()
    category_en = str(existing_article.get('categoryEn') or CATEGORY_TRANSLATIONS.get(category, '')).strip()
    slug = str(existing_article.get('slug') or '').strip()
    published_at = str(existing_article.get('publishedAt') or date_str).strip()

    prompt = build_revision_prompt(existing_article, revision_notes, date_str)
    stage1_resp, model_used = call_gemini_with_fallback(
        api_key=api_key,
        model_chain=model_chain,
        prompt=prompt,
        kind=kind,
        temperature=0.35 if kind == 'nonfiksi' else 0.75,
        require_grounding=(kind == 'nonfiksi'),
    )
    draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))

    if kind == 'nonfiksi':
        # Combine newly grounded chunks with existing verified sources, then re-verify live HTTP status
        combined_chunks = extract_raw_grounded_chunks(stage1_resp)
        for prev_src in (existing_article.get('sources') or []):
            if isinstance(prev_src, dict) and prev_src.get('label') and prev_src.get('url'):
                combined_chunks.append({'label': str(prev_src['label']), 'url': str(prev_src['url'])})
        verified_sources = collect_verified_grounded_sources(combined_chunks, max_sources=6)
        if len(verified_sources) < min_sources:
            raise RuntimeError(
                f'Strict grounding gate failed during revision: only {len(verified_sources)} live verified source(s) '
                f'found (minimum required: {min_sources}).'
            )

        revised_article, audit_info = audit_nonfiksi_draft(
            api_key=api_key,
            model_used=model_used,
            model_chain=model_chain,
            draft_payload=draft_raw,
            verified_sources=verified_sources,
            current_date=date_str,
        )
        article_raw = revised_article
        final_sources = verified_sources
    else:
        article_raw = draft_raw
        final_sources = []
        audit_info = {
            'auditModelUsed': None,
            'confidence': 'fiction',
            'corrections': [],
            'warnings': [],
        }

    pub_mod = load_module('publish_from_payload', root / 'scripts' / 'publish-from-payload.py')
    raw_title = str(article_raw.get('title') or existing_article.get('title') or '').strip()
    if not raw_title:
        raise ValueError('Revised article is missing title.')

    fixed_slug = pub_mod.validate_slug(slug or article_raw.get('slug'), raw_title)
    payload: dict = {
        'slug': fixed_slug,
        'kind': kind,
        'category': category,
        'title': raw_title,
        'excerpt': str(article_raw.get('excerpt') or '').strip(),
        'publishedAt': published_at,
        'paragraphs': article_raw.get('paragraphs'),
        'upsert': True,
    }
    if category_en:
        payload['categoryEn'] = category_en
    if str(article_raw.get('titleEn') or '').strip():
        payload['titleEn'] = str(article_raw['titleEn']).strip()
    if str(article_raw.get('excerptEn') or '').strip():
        payload['excerptEn'] = str(article_raw['excerptEn']).strip()
    if final_sources:
        payload['sources'] = final_sources

    entry, _, _ = pub_mod.prepare_entry(payload, existing_item=existing_article)
    # Remove updatedAt on unpublished drafts if equal to publishedAt
    if entry.get('updatedAt') == entry.get('publishedAt'):
        entry.pop('updatedAt', None)
    clean_entry = sanitize_value(entry)

    report = sanitize_value({
        'slug': clean_entry['slug'],
        'kind': clean_entry['kind'],
        'category': clean_entry['category'],
        'title': clean_entry['title'],
        'titleEn': clean_entry.get('titleEn', ''),
        'excerpt': clean_entry['excerpt'],
        'modelUsed': model_used,
        'auditModelUsed': audit_info['auditModelUsed'],
        'confidence': audit_info['confidence'],
        'verifiedSources': final_sources,
        'corrections': audit_info['corrections'],
        'warnings': audit_info['warnings'],
        'revisionNotesApplied': revision_notes.strip(),
    })
    return (clean_entry, report)


def generate_article_with_report(
    api_key: str,
    model: str = DEFAULT_MODEL,
    kind_arg: str = 'auto',
    category_arg: str = '',
    topic: str = '',
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
    queue_file: Path | None = None,
    slot_offset: int = 0,
) -> tuple[dict, dict]:
    if not api_key or not api_key.strip():
        raise ValueError('GEMINI_API_KEY is required.')

    model_chain = build_model_chain(model)
    cur_date = current_date or today_wib_date()
    date_str = cur_date.isoformat()
    kind, category, category_en = resolve_rubric(kind_arg, category_arg, cur_date, slot_offset=slot_offset)

    berita_path = root / 'berita.json'
    berita_data = json.loads(berita_path.read_text(encoding='utf-8')) if berita_path.exists() else {'items': []}
    existing_items = list(berita_data.get('items') or [])
    if queue_file and queue_file.exists():
        q_data = json.loads(queue_file.read_text(encoding='utf-8'))
        for draft in (q_data.get('drafts') or []):
            art = draft.get('article') if isinstance(draft, dict) else None
            if isinstance(art, dict) and art.get('title'):
                existing_items.insert(0, art)
    existing_slugs = {str(item.get('slug') or '') for item in existing_items}

    prompt = build_prompt(kind, category, category_en, topic, existing_items, date_str)
    stage1_resp, model_used = call_gemini_with_fallback(
        api_key=api_key,
        model_chain=model_chain,
        prompt=prompt,
        kind=kind,
        temperature=0.45 if kind == 'nonfiksi' else 0.85,
        require_grounding=(kind == 'nonfiksi'),
    )

    draft_raw = sanitize_value(extract_json_object(extract_model_text(stage1_resp)))

    if kind == 'nonfiksi':
        raw_chunks = extract_raw_grounded_chunks(stage1_resp)
        verified_sources = collect_verified_grounded_sources(raw_chunks, max_sources=6)
        if len(verified_sources) < min_sources:
            raise RuntimeError(
                f'Strict grounding gate failed: only {len(verified_sources)} live verified source(s) '
                f'found (minimum required: {min_sources}). Refusing to generate unverified nonfiction article.'
            )

        # Stage 2 fact-check audit pass; always keep verified live sources untouched
        revised_article, audit_info = audit_nonfiksi_draft(
            api_key=api_key,
            model_used=model_used,
            model_chain=model_chain,
            draft_payload=draft_raw,
            verified_sources=verified_sources,
            current_date=date_str,
        )
        article_raw = revised_article
        final_sources = verified_sources
    else:
        article_raw = draft_raw
        verified_sources = []
        final_sources = []
        audit_info = {
            'auditModelUsed': None,
            'confidence': 'fiction',
            'corrections': [],
            'warnings': [],
        }

    pub_mod = load_module('publish_from_payload', root / 'scripts' / 'publish-from-payload.py')
    raw_title = str(article_raw.get('title') or '').strip()
    if not raw_title:
        raise ValueError('Generated article is missing title.')

    base_slug = pub_mod.validate_slug(article_raw.get('slug'), raw_title)
    unique_slug = ensure_unique_slug(base_slug, existing_slugs, date_str)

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
    if final_sources:
        payload['sources'] = final_sources

    entry, _, _ = pub_mod.prepare_entry(payload, existing_item=None)
    clean_entry = sanitize_value(entry)

    report = sanitize_value({
        'slug': clean_entry['slug'],
        'kind': clean_entry['kind'],
        'category': clean_entry['category'],
        'title': clean_entry['title'],
        'titleEn': clean_entry.get('titleEn', ''),
        'excerpt': clean_entry['excerpt'],
        'modelUsed': model_used,
        'auditModelUsed': audit_info['auditModelUsed'],
        'confidence': audit_info['confidence'],
        'verifiedSources': final_sources,
        'corrections': audit_info['corrections'],
        'warnings': audit_info['warnings'],
    })
    return (clean_entry, report)


def generate_article(
    api_key: str,
    model: str = DEFAULT_MODEL,
    kind_arg: str = 'auto',
    category_arg: str = '',
    topic: str = '',
    root: Path = ROOT,
    current_date: date | None = None,
    min_sources: int = DEFAULT_MIN_SOURCES,
) -> dict:
    entry, _ = generate_article_with_report(
        api_key=api_key,
        model=model,
        kind_arg=kind_arg,
        category_arg=category_arg,
        topic=topic,
        root=root,
        current_date=current_date,
        min_sources=min_sources,
    )
    return entry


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
    parser = argparse.ArgumentParser(
        description='Generate and verify a bilingual article using Carbon/Neon/Helium/Hydrogen Gemini models.'
    )
    parser.add_argument('--kind', default=os.environ.get('INPUT_KIND') or 'auto', choices=['auto', 'nonfiksi', 'fiksi'])
    parser.add_argument('--category', default=os.environ.get('INPUT_CATEGORY') or '')
    parser.add_argument('--topic', default=os.environ.get('INPUT_TOPIC') or '')
    parser.add_argument('--model', default=os.environ.get('GEMINI_MODEL') or DEFAULT_MODEL)
    parser.add_argument('--min-sources', type=int, default=DEFAULT_MIN_SOURCES)
    parser.add_argument('--queue-file', type=Path, default=None, help='Include queued draft titles/slugs for anti-duplicate checks')
    parser.add_argument('--slot-offset', type=int, default=0, help='Offset for auto rubric rotation during batch stock creation')
    parser.add_argument('--report-file', type=Path, default=None, help='Write JSON audit report to this path')
    parser.add_argument('--output-json', type=Path, default=None, help='Write {article, report} JSON to this path without updating berita.json')
    parser.add_argument('--revise-from', type=Path, default=None, help='Path to existing article JSON to revise')
    parser.add_argument('--revision-notes', default=os.environ.get('INPUT_REVISION_NOTES') or '', help='Revision notes when using --revise-from')
    parser.add_argument('--dry-run', action='store_true', help='Validate and print generated JSON without saving or publishing')
    parser.add_argument('--via-api', action='store_true', help='Send generated article to POST /api/publish instead of writing locally')
    args = parser.parse_args()

    try:
        api_key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not api_key:
            raise ValueError('GEMINI_API_KEY environment variable is not set.')

        if args.revise_from is not None:
            existing_data = json.loads(args.revise_from.read_text(encoding='utf-8'))
            existing_article = existing_data.get('article') if isinstance(existing_data, dict) and 'article' in existing_data else existing_data
            entry, report = revise_article_with_report(
                api_key=api_key,
                model=args.model,
                existing_article=existing_article,
                revision_notes=args.revision_notes,
                root=ROOT,
                min_sources=args.min_sources,
            )
        else:
            entry, report = generate_article_with_report(
                api_key=api_key,
                model=args.model,
                kind_arg=args.kind,
                category_arg=args.category,
                topic=args.topic,
                root=ROOT,
                min_sources=args.min_sources,
                queue_file=args.queue_file,
                slot_offset=args.slot_offset,
            )

        if args.report_file:
            args.report_file.parent.mkdir(parents=True, exist_ok=True)
            args.report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

        if args.output_json:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(
                json.dumps({'article': entry, 'report': report}, indent=2, ensure_ascii=False) + '\n',
                encoding='utf-8',
            )
            print(f"Wrote draft '{entry['slug']}' ({report['modelUsed']}, confidence={report['confidence']}) -> {args.output_json}")
            return 0

        if args.dry_run:
            print(json.dumps({'article': entry, 'report': report}, indent=2, ensure_ascii=False))
            return 0

        if args.via_api:
            api_url = os.environ.get('PUBLISH_API_URL', DEFAULT_API_URL).strip() or DEFAULT_API_URL
            article_key = os.environ.get('ARTICLE_API_KEY', '').strip()
            result = publish_via_api(entry, api_url, article_key)
            print(f"Queued via API ({report['modelUsed']}): {entry['slug']} -> {result.get('articleUrl', api_url)}")
            return 0

        publish_locally(entry, ROOT)
        print(
            f"Built '{entry['title']}' ({report['modelUsed']}, confidence={report['confidence']}) "
            f"-> artikel/{entry['slug']}.html"
        )
        return 0
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
