"""Validate and submit one or more bilingual drafts directly to the isolated draft-queue branch.

Designed for local agents (Codex, ChatGPT Desktop, Antigravity) working inside d:\\portofolio-main
so drafts land directly in https://khoharrohman.my.id/review.html on the next open
07:00 / 12:00 / 17:00 WIB slot without touching the main branch.

Usage:
  python scripts/submit-draft.py path/to/draft.json
  python scripts/submit-draft.py path/to/batch.json --dry-run
  python scripts/submit-draft.py - < draft.json
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_URL = 'https://khoharrohman.my.id/api/drafts'
REVIEW_URL = 'https://khoharrohman.my.id/review.html'


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def parse_git_remote(root: Path) -> tuple[str, str, str]:
    cfg_path = root / '.git' / 'config'
    if not cfg_path.exists():
        raise RuntimeError('Repository .git/config not found.')
    cfg = cfg_path.read_text(encoding='utf-8')
    match = re.search(
        r'url\s*=\s*https://(?:[^:@]+:)?([^@\s]+)@github\.com/([^/\s]+)/([^\s/]+?)(?:\.git)?\s*$',
        cfg,
        re.M,
    )
    if match:
        return (match.group(1), match.group(2), match.group(3))

    env_token = os.environ.get('GITHUB_TOKEN', '').strip()
    match_repo = re.search(
        r'url\s*=\s*https://github\.com/([^/\s]+)/([^\s/]+?)(?:\.git)?\s*$',
        cfg,
        re.M,
    )
    if env_token and match_repo:
        return (env_token, match_repo.group(1), match_repo.group(2))

    raise RuntimeError(
        'GitHub credentials not found in .git/config or GITHUB_TOKEN env var. '
        'Use --via-api with ARTICLE_API_KEY instead.'
    )


def normalize_input_items(raw_data) -> list[tuple[dict, dict]]:
    items = raw_data if isinstance(raw_data, list) else [raw_data]
    out: list[tuple[dict, dict]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f'Item #{idx + 1} must be a JSON object.')
        if 'article' in item and isinstance(item['article'], dict):
            article = item['article']
            report = item.get('report') if isinstance(item.get('report'), dict) else {}
        else:
            article = item
            report = {}
        out.append((article, report))
    if not out:
        raise ValueError('Input JSON contains no draft items.')
    return out


def fetch_remote_queue(token: str, owner: str, repo: str) -> tuple[str | None, dict]:
    url = f'https://api.github.com/repos/{owner}/{repo}/contents/drafts/queue.json?ref=draft-queue'
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'khoharrohman-submit-draft/1.0',
    }
    req = urllib.request.Request(url, headers=headers, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            meta = json.loads(resp.read().decode('utf-8'))
        decoded = base64.b64decode(meta['content']).decode('utf-8')
        data = json.loads(decoded) if decoded.strip() else {'updatedAt': None, 'drafts': []}
        if not isinstance(data.get('drafts'), list):
            data['drafts'] = []
        return (meta.get('sha'), data)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return (None, {'updatedAt': None, 'drafts': []})
        raise RuntimeError(f'Failed to read remote draft-queue (HTTP {exc.code}).') from exc


def save_remote_queue(token: str, owner: str, repo: str, sha: str | None, data: dict, message: str) -> str:
    url = f'https://api.github.com/repos/{owner}/{repo}/contents/drafts/queue.json'
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'Content-Type': 'application/json',
        'User-Agent': 'khoharrohman-submit-draft/1.0',
    }
    encoded = base64.b64encode((json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')).decode('ascii')
    payload: dict = {
        'message': message,
        'content': encoded,
        'branch': 'draft-queue',
    }
    if sha:
        payload['sha'] = sha
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='PUT')
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            res = json.loads(resp.read().decode('utf-8'))
        return str((res.get('commit') or {}).get('sha') or '')[:7]
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')[:300]
        raise RuntimeError(f'Failed to update remote draft-queue (HTTP {exc.code}): {body}') from exc


def submit_via_api(entry: dict, report: dict, api_url: str, api_key: str, scheduled_at: str | None) -> dict:
    payload: dict = {
        'action': 'submit',
        'article': entry,
        'report': report,
    }
    if scheduled_at:
        payload['scheduledAt'] = scheduled_at
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'X-API-Key': api_key,
            'User-Agent': 'khoharrohman-submit-draft/1.0',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')[:300]
        raise RuntimeError(f'POST {api_url} failed (HTTP {exc.code}): {body}') from exc


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Validate (anti-AI-slop + live HTTP sources) and submit drafts directly to draft-queue.'
    )
    parser.add_argument('input_file', help='Path to JSON file (single draft or array), or "-" for stdin')
    parser.add_argument('--publish-hours', default='7,12,17', help='Daily WIB slots (default: 7,12,17)')
    parser.add_argument('--scheduled-at', default=None, help='Optional explicit WIB ISO timestamp (single draft only)')
    parser.add_argument('--model-label', default='chatgpt-codex', help='Author/model label recorded in report if omitted')
    parser.add_argument('--min-sources', type=int, default=2, help='Minimum live verified HTTP 200 sources for nonfiksi')
    parser.add_argument('--skip-url-check', action='store_true', help='Skip live HTTP check on source URLs')
    parser.add_argument('--allow-slop', action='store_true', help='Warn instead of failing if detect_ai_slop finds matches')
    parser.add_argument('--via-api', action='store_true', help='Submit via POST /api/drafts using ARTICLE_API_KEY env var')
    parser.add_argument('--dry-run', action='store_true', help='Validate everything without writing to remote queue')
    args = parser.parse_args()

    try:
        if args.input_file == '-':
            raw_text = sys.stdin.read()
        else:
            raw_text = Path(args.input_file).read_text(encoding='utf-8')
        raw_data = json.loads(raw_text)
        pairs = normalize_input_items(raw_data)

        ag = load_module('auto_gen', ROOT / 'scripts' / 'auto-generate-article.py')
        pub = load_module('pub_payload', ROOT / 'scripts' / 'publish-from-payload.py')
        dq = load_module('draft_queue', ROOT / 'scripts' / 'draft-queue.py')
        publish_hours = dq.parse_publish_hours(args.publish_hours)

        berita_path = ROOT / 'berita.json'
        berita_items = json.loads(berita_path.read_text(encoding='utf-8')).get('items', []) if berita_path.exists() else []
        published_slugs = {str(it.get('slug') or '') for it in berita_items}

        validated: list[tuple[dict, dict]] = []
        batch_slugs: set[str] = set()

        for idx, (raw_article, raw_report) in enumerate(pairs, start=1):
            clean_raw = ag.sanitize_value(raw_article)
            clean_raw.setdefault('publishedAt', pub.today_wib())
            entry, _, _ = pub.prepare_entry(clean_raw, existing_item=None)
            entry = ag.sanitize_value(entry)
            slug = entry['slug']

            if slug in published_slugs:
                raise ValueError(f"Item #{idx}: slug '{slug}' is already published in berita.json.")
            if slug in batch_slugs:
                raise ValueError(f"Item #{idx}: duplicate slug '{slug}' inside the same input batch.")

            slop_flags = ag.detect_ai_slop(entry)
            if slop_flags:
                joined = '\n  - '.join(slop_flags)
                if args.allow_slop:
                    print(f"Warning (item #{idx} '{slug}'): AI-slop flags:\n  - {joined}", file=sys.stderr)
                else:
                    raise ValueError(
                        f"Item #{idx} ('{slug}') failed anti-AI-slop check. Fix these before submitting:\n  - {joined}"
                    )

            if entry['kind'] == 'nonfiksi':
                sources = list(entry.get('sources') or [])
                if len(sources) < args.min_sources:
                    raise ValueError(
                        f"Item #{idx} ('{slug}'): nonfiksi requires at least {args.min_sources} sources (got {len(sources)})."
                    )
                if not args.skip_url_check:
                    verified_sources = []
                    for src in sources:
                        src_url = str(src.get('url') or '').strip()
                        is_live, final_url = ag.verify_source_url(src_url)
                        if not is_live or not final_url:
                            raise ValueError(f"Item #{idx} ('{slug}'): source URL is unreachable or not HTTP 200..399: {src_url}")
                        updated_src = dict(src)
                        updated_src['url'] = final_url
                        verified_sources.append(updated_src)
                    entry['sources'] = verified_sources
            else:
                entry.pop('sources', None)

            report = ag.sanitize_value({
                'slug': slug,
                'kind': entry['kind'],
                'category': entry['category'],
                'title': entry['title'],
                'titleEn': entry.get('titleEn', ''),
                'excerpt': entry['excerpt'],
                'modelUsed': str(raw_report.get('modelUsed') or args.model_label),
                'auditModelUsed': raw_report.get('auditModelUsed'),
                'groundingMode': str(
                    raw_report.get('groundingMode')
                    or ('web_search' if entry['kind'] == 'nonfiksi' else 'none_fiction')
                ),
                'confidence': str(
                    raw_report.get('confidence')
                    or ('high' if entry['kind'] == 'nonfiksi' else 'fiction')
                ),
                'verifiedSources': list(entry.get('sources') or []),
                'corrections': list(raw_report.get('corrections') or []),
                'warnings': list(raw_report.get('warnings') or []),
                'slopFlagsDetected': [],
                'slopFlagsRemaining': slop_flags,
            })

            validated.append((entry, report))
            batch_slugs.add(slug)

        if args.via_api:
            api_key = os.environ.get('ARTICLE_API_KEY', '').strip()
            api_url = os.environ.get('DRAFTS_API_URL', DEFAULT_API_URL).strip() or DEFAULT_API_URL
            if not api_key and not args.dry_run:
                raise ValueError('ARTICLE_API_KEY environment variable is required for --via-api.')
            for entry, report in validated:
                if args.dry_run:
                    print(f"[DRY-RUN API] OK: {entry['slug']} ({entry['kind']}, {entry['category']})")
                else:
                    res = submit_via_api(
                        entry,
                        report,
                        api_url,
                        api_key,
                        args.scheduled_at if len(validated) == 1 else None,
                    )
                    print(f"Submitted via API: {entry['slug']} -> {res.get('scheduledAt')} ({REVIEW_URL})")
            return 0

        token, owner, repo = parse_git_remote(ROOT)
        sha, queue_data = fetch_remote_queue(token, owner, repo)
        drafts = list(queue_data.get('drafts') or [])
        queued_slugs = {str(d.get('id') or '') for d in drafts}

        now = dq.now_wib()
        now_iso = dq.iso_wib(now)
        assigned: list[tuple[str, str, str]] = []

        for entry, report in validated:
            slug = entry['slug']
            if slug in queued_slugs:
                raise ValueError(f"Slug '{slug}' is already in draft-queue.")
            if args.scheduled_at and len(validated) == 1:
                slot_dt = dq.parse_wib(args.scheduled_at)
            else:
                slot_dt = dq.next_available_slot(drafts, publish_hours=publish_hours, now=now)
            slot_iso = dq.iso_wib(slot_dt)

            drafts.append({
                'id': slug,
                'status': 'pending_review',
                'createdAt': now_iso,
                'updatedAt': now_iso,
                'scheduledAt': slot_iso,
                'autoPublishAt': slot_iso,
                'revisionCount': 0,
                'revisionHistory': [],
                'article': entry,
                'report': report,
            })
            queued_slugs.add(slug)
            assigned.append((slug, slot_iso, entry['title']))

        if args.dry_run:
            print(f"DRY-RUN PASSED ({len(assigned)} draft(s) valid, 0 slop flags):")
            for slug, slot_iso, title in assigned:
                print(f"  - {slot_iso} | {slug} | {title}")
            return 0

        queue_data['drafts'] = dq.sort_drafts_chronologically(drafts)
        queue_data['updatedAt'] = now_iso
        msg = (
            f"draft-queue: submit {assigned[0][0]}"
            if len(assigned) == 1
            else f"draft-queue: submit {len(assigned)} drafts"
        )
        commit_sha = save_remote_queue(token, owner, repo, sha, queue_data, msg)
        print(f"Submitted {len(assigned)} draft(s) to draft-queue (commit {commit_sha}).")
        for slug, slot_iso, title in assigned:
            print(f"  - {slot_iso} | {slug} | {title}")
        print(f"Review URL: {REVIEW_URL}")
        return 0
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
