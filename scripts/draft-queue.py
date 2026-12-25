"""Manage drafts/queue.json on the isolated draft-queue branch as a multi-slot scheduled stock bank.

Default publishing slots: 07:00, 12:00, and 17:00 WIB (3 articles/day).

Subcommands:
  add             --draft-json <path> [--scheduled-at <ISO>] [--publish-hours 7,12,17]
  update-revision --id <slug> --draft-json <path> --notes <text> [--publish-hours 7,12,17]
  shift-revision  --id <slug> [--publish-hours 7,12,17]
  reschedule      --id <slug> --scheduled-at <ISO>
  get             --id <slug> --out <path> [--refresh-published-date]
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
DEFAULT_PUBLISH_HOURS = (7, 12, 17)


def parse_publish_hours(raw: str | tuple[int, ...] | list[int] | None) -> tuple[int, ...]:
    if raw is None:
        return DEFAULT_PUBLISH_HOURS
    if isinstance(raw, (tuple, list)):
        hours = sorted({max(0, min(23, int(h))) for h in raw})
        return tuple(hours) if hours else DEFAULT_PUBLISH_HOURS
    parts = [p.strip() for p in str(raw).split(',') if p.strip()]
    hours = sorted({max(0, min(23, int(p))) for p in parts})
    return tuple(hours) if hours else DEFAULT_PUBLISH_HOURS


def now_wib() -> datetime:
    return datetime.now(WIB).replace(microsecond=0)


def iso_wib(dt: datetime) -> str:
    return dt.astimezone(WIB).replace(microsecond=0).isoformat()


def parse_wib(raw_ts: str) -> datetime:
    dt = datetime.fromisoformat(raw_ts.strip().replace('Z', '+00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WIB)
    return dt.astimezone(WIB).replace(microsecond=0)


def draft_slot_iso(draft: dict) -> str:
    return str(draft.get('scheduledAt') or draft.get('autoPublishAt') or '')


def next_available_slot(
    drafts: list[dict],
    publish_hour: int | None = None,
    now: datetime | None = None,
    exclude_id: str = '',
    publish_hours: tuple[int, ...] | list[int] | None = None,
    min_after: datetime | None = None,
) -> datetime:
    cur = (now or now_wib()).astimezone(WIB).replace(microsecond=0)
    if publish_hours is not None:
        hours = parse_publish_hours(publish_hours)
    elif publish_hour is not None:
        hours = (max(0, min(23, int(publish_hour))),)
    else:
        hours = DEFAULT_PUBLISH_HOURS

    occupied_slots: set[tuple[str, int]] = set()
    for draft in drafts:
        if exclude_id and draft.get('id') == exclude_id:
            continue
        raw_slot = draft_slot_iso(draft)
        if not raw_slot:
            continue
        try:
            dt = parse_wib(raw_slot)
            occupied_slots.add((dt.date().isoformat(), dt.hour))
        except ValueError:
            continue

    floor_dt = cur + timedelta(minutes=15)
    if min_after is not None:
        min_wib = min_after.astimezone(WIB).replace(microsecond=0)
        if min_wib >= floor_dt:
            floor_dt = min_wib + timedelta(minutes=1)

    candidate_date = floor_dt.date()
    for _ in range(3650):
        date_iso = candidate_date.isoformat()
        for hour in hours:
            slot_dt = datetime(
                candidate_date.year,
                candidate_date.month,
                candidate_date.day,
                hour,
                0,
                0,
                tzinfo=WIB,
            )
            if slot_dt < floor_dt:
                continue
            if (date_iso, hour) in occupied_slots:
                continue
            return slot_dt
        candidate_date += timedelta(days=1)

    raise RuntimeError('Unable to allocate an available publishing slot.')


def shift_draft_for_revision(
    drafts: list[dict],
    draft_id: str,
    publish_hours: tuple[int, ...] | list[int] = DEFAULT_PUBLISH_HOURS,
    now: datetime | None = None,
) -> tuple[list[dict], dict | None]:
    """Yield the revised draft's earlier slot to the next ready pending_review draft
    and move the revised draft back to that draft's slot (or next open slot if none).
    Returns (sorted_drafts, promoted_draft_or_none).
    """
    cur = (now or now_wib()).astimezone(WIB).replace(microsecond=0)
    ordered = sort_drafts_chronologically(drafts)
    target_idx = next((idx for idx, d in enumerate(ordered) if d.get('id') == draft_id), -1)
    if target_idx == -1:
        raise ValueError(f"Draft '{draft_id}' not found.")

    target = ordered[target_idx]
    target_slot_raw = draft_slot_iso(target)
    target_dt = parse_wib(target_slot_raw) if target_slot_raw else cur

    next_ready = None
    for cand in ordered[target_idx + 1:]:
        if cand.get('status') == 'pending_review' and draft_slot_iso(cand):
            next_ready = cand
            break

    now_iso = iso_wib(cur)
    if next_ready is not None:
        next_slot_raw = draft_slot_iso(next_ready)
        next_ready['scheduledAt'] = target_slot_raw or iso_wib(target_dt)
        next_ready['autoPublishAt'] = next_ready['scheduledAt']
        next_ready['updatedAt'] = now_iso

        target['scheduledAt'] = next_slot_raw
        target['autoPublishAt'] = next_slot_raw
        target['updatedAt'] = now_iso
    else:
        later_slot = next_available_slot(
            ordered,
            publish_hours=publish_hours,
            now=cur,
            exclude_id=draft_id,
            min_after=max(cur, target_dt),
        )
        later_iso = iso_wib(later_slot)
        target['scheduledAt'] = later_iso
        target['autoPublishAt'] = later_iso
        target['updatedAt'] = now_iso

    return (sort_drafts_chronologically(ordered), next_ready)


def sort_drafts_chronologically(drafts: list[dict]) -> list[dict]:
    def key_fn(draft: dict):
        raw_slot = draft_slot_iso(draft)
        if raw_slot:
            try:
                return (0, parse_wib(raw_slot).timestamp(), str(draft.get('id') or ''))
            except ValueError:
                pass
        return (1, float('inf'), str(draft.get('id') or ''))

    return sorted(drafts, key=key_fn)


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
    data['drafts'] = sort_drafts_chronologically(data.get('drafts') or [])
    data['updatedAt'] = iso_wib(now_wib())
    queue_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def load_draft_payload(draft_json: Path) -> tuple[dict, dict]:
    raw = json.loads(draft_json.read_text(encoding='utf-8'))
    if not isinstance(raw, dict) or 'article' not in raw or not isinstance(raw['article'], dict):
        raise ValueError('Draft JSON must be an object containing an "article" object.')
    article = raw['article']
    report = raw.get('report') if isinstance(raw.get('report'), dict) else {}
    return (article, report)


def cmd_add(
    queue_file: Path,
    draft_json: Path,
    scheduled_at: str | None,
    publish_hours: tuple[int, ...],
) -> None:
    article, report = load_draft_payload(draft_json)
    draft_id = str(article.get('slug') or '').strip()
    if not draft_id:
        raise ValueError('Draft article is missing slug.')
    now = now_wib()

    data = load_queue(queue_file)
    other_drafts = [d for d in data['drafts'] if d.get('id') != draft_id]
    if scheduled_at and scheduled_at.strip():
        slot_dt = parse_wib(scheduled_at)
    else:
        slot_dt = next_available_slot(other_drafts, publish_hours=publish_hours, now=now)
    slot_iso = iso_wib(slot_dt)

    record = {
        'id': draft_id,
        'status': 'pending_review',
        'createdAt': iso_wib(now),
        'updatedAt': iso_wib(now),
        'scheduledAt': slot_iso,
        'autoPublishAt': slot_iso,
        'revisionCount': 0,
        'revisionHistory': [],
        'article': article,
        'report': report,
    }
    other_drafts.append(record)
    data['drafts'] = other_drafts
    save_queue(queue_file, data)
    print(draft_id)


def cmd_update_revision(
    queue_file: Path,
    draft_id: str,
    draft_json: Path,
    notes: str,
    publish_hours: tuple[int, ...],
) -> None:
    article, report = load_draft_payload(draft_json)
    now = now_wib()

    data = load_queue(queue_file)
    existing = next((d for d in data['drafts'] if d.get('id') == draft_id), None)

    keep_slot: datetime | None = None
    if existing is not None:
        raw_slot = draft_slot_iso(existing)
        if raw_slot:
            try:
                parsed_slot = parse_wib(raw_slot)
                if parsed_slot > now + timedelta(minutes=15):
                    keep_slot = parsed_slot
            except ValueError:
                pass

    slot_dt = keep_slot or next_available_slot(
        data['drafts'],
        publish_hours=publish_hours,
        now=now,
        exclude_id=draft_id,
    )
    slot_iso = iso_wib(slot_dt)

    if existing is None:
        record = {
            'id': draft_id,
            'status': 'pending_review',
            'createdAt': iso_wib(now),
            'updatedAt': iso_wib(now),
            'scheduledAt': slot_iso,
            'autoPublishAt': slot_iso,
            'revisionCount': 1,
            'revisionHistory': [{'at': iso_wib(now), 'notes': notes.strip()}] if notes and notes.strip() else [],
            'article': article,
            'report': report,
        }
        data['drafts'].append(record)
    else:
        history = list(existing.get('revisionHistory') or [])
        if notes and notes.strip():
            history.append({'at': iso_wib(now), 'notes': notes.strip()})
        existing['article'] = article
        existing['report'] = report
        existing['status'] = 'pending_review'
        existing['updatedAt'] = iso_wib(now)
        existing['scheduledAt'] = slot_iso
        existing['autoPublishAt'] = slot_iso
        existing['revisionCount'] = int(existing.get('revisionCount') or 0) + 1
        existing['revisionHistory'] = history
        existing.pop('lastRevisionNotes', None)
        existing.pop('lastError', None)

    save_queue(queue_file, data)
    print(draft_id)


def cmd_shift_revision(queue_file: Path, draft_id: str, publish_hours: tuple[int, ...]) -> None:
    data = load_queue(queue_file)
    shifted, promoted = shift_draft_for_revision(data['drafts'], draft_id, publish_hours=publish_hours)
    data['drafts'] = shifted
    save_queue(queue_file, data)
    target = next(d for d in data['drafts'] if d.get('id') == draft_id)
    print(json.dumps({
        'id': draft_id,
        'scheduledAt': target.get('scheduledAt'),
        'promotedId': promoted.get('id') if promoted else None,
        'promotedScheduledAt': promoted.get('scheduledAt') if promoted else None,
    }, ensure_ascii=False))


def cmd_reschedule(queue_file: Path, draft_id: str, scheduled_at_raw: str) -> None:
    data = load_queue(queue_file)
    found = next((d for d in data['drafts'] if d.get('id') == draft_id), None)
    if found is None:
        raise ValueError(f"Draft '{draft_id}' not found in {queue_file}.")
    slot_iso = iso_wib(parse_wib(scheduled_at_raw))
    found['scheduledAt'] = slot_iso
    found['autoPublishAt'] = slot_iso
    found['updatedAt'] = iso_wib(now_wib())
    save_queue(queue_file, data)
    print(slot_iso)


def cmd_get(queue_file: Path, draft_id: str, out_path: Path, refresh_date: bool = False) -> None:
    data = load_queue(queue_file)
    found = next((d for d in data['drafts'] if d.get('id') == draft_id), None)
    if found is None:
        raise ValueError(f"Draft '{draft_id}' not found in {queue_file}.")
    article = dict(found['article'])
    if refresh_date:
        article['publishedAt'] = now_wib().date().isoformat()
        article.pop('updatedAt', None)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(article, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(str(out_path))


def cmd_remove(queue_file: Path, draft_id: str) -> None:
    data = load_queue(queue_file)
    before = len(data['drafts'])
    data['drafts'] = [d for d in data['drafts'] if d.get('id') != draft_id]
    save_queue(queue_file, data)
    removed = before - len(data['drafts'])
    print(f'removed={removed}')


def cmd_due(queue_file: Path, out_path: Path | None) -> None:
    data = load_queue(queue_file)
    now = now_wib()
    due_list: list[dict] = []
    for draft in sort_drafts_chronologically(data['drafts']):
        if draft.get('status') != 'pending_review':
            continue
        raw_ts = draft_slot_iso(draft)
        if not raw_ts:
            continue
        try:
            target = parse_wib(raw_ts)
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
    parser = argparse.ArgumentParser(description='Manage isolated scheduled article stock queue JSON.')
    parser.add_argument('--queue-file', type=Path, default=Path('drafts/queue.json'))
    sub = parser.add_subparsers(dest='command', required=True)

    p_add = sub.add_parser('add')
    p_add.add_argument('--draft-json', type=Path, required=True)
    p_add.add_argument('--scheduled-at', default=None)
    p_add.add_argument('--publish-hour', type=int, default=None)
    p_add.add_argument('--publish-hours', default='7,12,17')

    p_rev = sub.add_parser('update-revision')
    p_rev.add_argument('--id', required=True)
    p_rev.add_argument('--draft-json', type=Path, required=True)
    p_rev.add_argument('--notes', default='')
    p_rev.add_argument('--publish-hour', type=int, default=None)
    p_rev.add_argument('--publish-hours', default='7,12,17')

    p_shift = sub.add_parser('shift-revision')
    p_shift.add_argument('--id', required=True)
    p_shift.add_argument('--publish-hours', default='7,12,17')

    p_resch = sub.add_parser('reschedule')
    p_resch.add_argument('--id', required=True)
    p_resch.add_argument('--scheduled-at', required=True)

    p_get = sub.add_parser('get')
    p_get.add_argument('--id', required=True)
    p_get.add_argument('--out', type=Path, required=True)
    p_get.add_argument('--refresh-published-date', action='store_true')

    p_rm = sub.add_parser('remove')
    p_rm.add_argument('--id', required=True)

    p_due = sub.add_parser('due')
    p_due.add_argument('--out', type=Path, default=None)

    args = parser.parse_args()
    try:
        if args.command == 'add':
            hours = (args.publish_hour,) if args.publish_hour is not None else parse_publish_hours(args.publish_hours)
            cmd_add(args.queue_file, args.draft_json, args.scheduled_at, hours)
        elif args.command == 'update-revision':
            hours = (args.publish_hour,) if args.publish_hour is not None else parse_publish_hours(args.publish_hours)
            cmd_update_revision(args.queue_file, args.id, args.draft_json, args.notes, hours)
        elif args.command == 'shift-revision':
            hours = parse_publish_hours(args.publish_hours)
            cmd_shift_revision(args.queue_file, args.id, hours)
        elif args.command == 'reschedule':
            cmd_reschedule(args.queue_file, args.id, args.scheduled_at)
        elif args.command == 'get':
            cmd_get(args.queue_file, args.id, args.out, args.refresh_published_date)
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
