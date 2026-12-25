"""Manage drafts/queue.json on the isolated draft-queue branch.

Subcommands:
  add             --draft-json <path> [--delay-hours 4]
  update-revision --id <slug> --draft-json <path> --notes <text> [--delay-hours 4]
  get             --id <slug> --out <path>
  remove          --id <slug>
  due             [--out <path>]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

WIB = timezone(timedelta(hours=7))


def now_wib() -> datetime:
    return datetime.now(WIB).replace(microsecond=0)


def iso_wib(dt: datetime) -> str:
    return dt.astimezone(WIB).replace(microsecond=0).isoformat()


def load_queue(queue_file: Path) -> dict:
    if not queue_file.exists():
        return {'updatedAt': None, 'drafts': []}
    data = json.loads(queue_file.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        return {'updatedAt': None, 'drafts': []}
    if not isinstance(data.get('drafts'), list):
        data['drafts'] = []
    return data


def save_queue(queue_file: Path, data: dict) -> None:
    queue_file.parent.mkdir(parents=True, exist_ok=True)
    data['updatedAt'] = iso_wib(now_wib())
    queue_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def load_draft_payload(draft_json: Path) -> tuple[dict, dict]:
    raw = json.loads(draft_json.read_text(encoding='utf-8'))
    if not isinstance(raw, dict) or 'article' not in raw or not isinstance(raw['article'], dict):
        raise ValueError('Draft JSON must be an object containing an "article" object.')
    article = raw['article']
    report = raw.get('report') if isinstance(raw.get('report'), dict) else {}
    return (article, report)


def cmd_add(queue_file: Path, draft_json: Path, delay_hours: float) -> None:
    article, report = load_draft_payload(draft_json)
    draft_id = str(article.get('slug') or '').strip()
    if not draft_id:
        raise ValueError('Draft article is missing slug.')
    now = now_wib()
    auto_publish = now + timedelta(hours=delay_hours)

    data = load_queue(queue_file)
    record = {
        'id': draft_id,
        'status': 'pending_review',
        'createdAt': iso_wib(now),
        'updatedAt': iso_wib(now),
        'autoPublishAt': iso_wib(auto_publish),
        'revisionCount': 0,
        'revisionHistory': [],
        'article': article,
        'report': report,
    }
    data['drafts'] = [d for d in data['drafts'] if d.get('id') != draft_id]
    data['drafts'].insert(0, record)
    save_queue(queue_file, data)
    print(draft_id)


def cmd_update_revision(queue_file: Path, draft_id: str, draft_json: Path, notes: str, delay_hours: float) -> None:
    article, report = load_draft_payload(draft_json)
    now = now_wib()
    auto_publish = now + timedelta(hours=delay_hours)

    data = load_queue(queue_file)
    existing = next((d for d in data['drafts'] if d.get('id') == draft_id), None)

    if existing is None:
        record = {
            'id': draft_id,
            'status': 'pending_review',
            'createdAt': iso_wib(now),
            'updatedAt': iso_wib(now),
            'autoPublishAt': iso_wib(auto_publish),
            'revisionCount': 1,
            'revisionHistory': [{'at': iso_wib(now), 'notes': notes.strip()}],
            'article': article,
            'report': report,
        }
        data['drafts'].insert(0, record)
    else:
        history = list(existing.get('revisionHistory') or [])
        if notes and notes.strip():
            history.append({'at': iso_wib(now), 'notes': notes.strip()})
        existing['article'] = article
        existing['report'] = report
        existing['status'] = 'pending_review'
        existing['updatedAt'] = iso_wib(now)
        existing['autoPublishAt'] = iso_wib(auto_publish)
        existing['revisionCount'] = int(existing.get('revisionCount') or 0) + 1
        existing['revisionHistory'] = history
        existing.pop('lastRevisionNotes', None)
        existing.pop('lastError', None)

    save_queue(queue_file, data)
    print(draft_id)


def cmd_get(queue_file: Path, draft_id: str, out_path: Path) -> None:
    data = load_queue(queue_file)
    found = next((d for d in data['drafts'] if d.get('id') == draft_id), None)
    if found is None:
        raise ValueError(f"Draft '{draft_id}' not found in {queue_file}.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(found['article'], indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(str(out_path))


def cmd_remove(queue_file: Path, draft_id: str) -> None:
    data = load_queue(queue_file)
    before = len(data['drafts'])
    data['drafts'] = [d for d in data['drafts'] if d.get('id') != draft_id]
    save_queue(queue_file, data)
    removed = before - len(data['drafts'])
    print(f"removed={removed}")


def cmd_due(queue_file: Path, out_path: Path | None) -> None:
    data = load_queue(queue_file)
    now = now_wib()
    due_list: list[dict] = []
    for draft in data['drafts']:
        if draft.get('status') != 'pending_review':
            continue
        raw_ts = draft.get('autoPublishAt')
        if not raw_ts or not isinstance(raw_ts, str):
            continue
        try:
            target = datetime.fromisoformat(raw_ts)
            if target.tzinfo is None:
                target = target.replace(tzinfo=WIB)
        except ValueError:
            continue
        if target <= now:
            due_list.append(draft)

    encoded = json.dumps(due_list, indent=2, ensure_ascii=False) + '\n'
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(encoded, encoding='utf-8')
    else:
        print(encoded, end='')


def main() -> int:
    parser = argparse.ArgumentParser(description='Manage isolated article draft queue JSON.')
    parser.add_argument('--queue-file', type=Path, default=Path('drafts/queue.json'))
    sub = parser.add_subparsers(dest='command', required=True)

    p_add = sub.add_parser('add')
    p_add.add_argument('--draft-json', type=Path, required=True)
    p_add.add_argument('--delay-hours', type=float, default=4.0)

    p_rev = sub.add_parser('update-revision')
    p_rev.add_argument('--id', required=True)
    p_rev.add_argument('--draft-json', type=Path, required=True)
    p_rev.add_argument('--notes', default='')
    p_rev.add_argument('--delay-hours', type=float, default=4.0)

    p_get = sub.add_parser('get')
    p_get.add_argument('--id', required=True)
    p_get.add_argument('--out', type=Path, required=True)

    p_rm = sub.add_parser('remove')
    p_rm.add_argument('--id', required=True)

    p_due = sub.add_parser('due')
    p_due.add_argument('--out', type=Path, default=None)

    args = parser.parse_args()
    try:
        if args.command == 'add':
            cmd_add(args.queue_file, args.draft_json, args.delay_hours)
        elif args.command == 'update-revision':
            cmd_update_revision(args.queue_file, args.id, args.draft_json, args.notes, args.delay_hours)
        elif args.command == 'get':
            cmd_get(args.queue_file, args.id, args.out)
        elif args.command == 'remove':
            cmd_remove(args.queue_file, args.id)
        elif args.command == 'due':
            cmd_due(args.queue_file, args.out)
        return 0
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
