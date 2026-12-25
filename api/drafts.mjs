import {
  corsHeaders,
  verifyApiKeyHeader,
  verifySessionCookie,
} from '../lib/review-auth.mjs';

const SITE_URL = 'https://khoharrohman.my.id';
const QUEUE_BRANCH = 'draft-queue';
const QUEUE_PATH = 'drafts/queue.json';
const PUBLISH_HOURS_WIB = [7, 12, 17];
const ALLOWED_MODELS = new Set([
  'gemini-4-neon',
  'gemini-4-carbon',
  'gemini-4-helium',
  'gemini-helium',
  'gemini-4-hydrogen',
]);

function json(data, status = 200) {
  return Response.json(data, {
    status,
    headers: {
      ...corsHeaders(),
      'Cache-Control': 'no-store',
    },
  });
}

function nowWibIso() {
  const wibMs = Date.now() + 7 * 60 * 60 * 1000;
  return new Date(wibMs).toISOString().replace(/\.\d{3}Z$/, '+07:00');
}

function normalizeWibIso(rawValue) {
  if (typeof rawValue !== 'string' || !rawValue.trim()) return null;
  let cleaned = rawValue.trim();
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(cleaned)) {
    cleaned = `${cleaned}:00+07:00`;
  } else if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/.test(cleaned)) {
    cleaned = `${cleaned}+07:00`;
  }
  const ms = Date.parse(cleaned);
  if (Number.isNaN(ms)) return null;
  const wibMs = ms + 7 * 60 * 60 * 1000;
  return new Date(wibMs).toISOString().replace(/\.\d{3}Z$/, '+07:00');
}

function sortDraftsChronologically(drafts) {
  return [...drafts].sort((a, b) => {
    const aMs = Date.parse(a.scheduledAt || a.autoPublishAt || '');
    const bMs = Date.parse(b.scheduledAt || b.autoPublishAt || '');
    const aValid = !Number.isNaN(aMs);
    const bValid = !Number.isNaN(bMs);
    if (aValid && bValid) return aMs - bMs;
    if (aValid) return -1;
    if (bValid) return 1;
    return String(a.id || '').localeCompare(String(b.id || ''));
  });
}

function wibDateAndHour(ms) {
  const shifted = new Date(ms + 7 * 60 * 60 * 1000);
  const y = shifted.getUTCFullYear();
  const m = String(shifted.getUTCMonth() + 1).padStart(2, '0');
  const d = String(shifted.getUTCDate()).padStart(2, '0');
  return { dateIso: `${y}-${m}-${d}`, hour: shifted.getUTCHours(), year: y, month: shifted.getUTCMonth(), day: shifted.getUTCDate() };
}

function makeWibSlotIso(year, monthZeroBased, day, hour) {
  const utcMs = Date.UTC(year, monthZeroBased, day, hour - 7, 0, 0);
  const shifted = new Date(utcMs + 7 * 60 * 60 * 1000);
  return {
    ms: utcMs,
    iso: shifted.toISOString().replace(/\.\d{3}Z$/, '+07:00'),
  };
}

function nextAvailableSlotWib(drafts, minAfterMs = Date.now(), excludeId = '') {
  const occupied = new Set();
  for (const d of drafts) {
    if (excludeId && d.id === excludeId) continue;
    const ms = Date.parse(d.scheduledAt || d.autoPublishAt || '');
    if (Number.isNaN(ms)) continue;
    const { dateIso, hour } = wibDateAndHour(ms);
    occupied.add(`${dateIso}#${hour}`);
  }

  const floorMs = Math.max(Date.now() + 15 * 60 * 1000, minAfterMs + 60 * 1000);
  const start = wibDateAndHour(floorMs);
  for (let offset = 0; offset < 3650; offset += 1) {
    const dayDate = new Date(Date.UTC(start.year, start.month, start.day + offset));
    const y = dayDate.getUTCFullYear();
    const m = dayDate.getUTCMonth();
    const d = dayDate.getUTCDate();
    const dateIso = `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    for (const hour of PUBLISH_HOURS_WIB) {
      const slot = makeWibSlotIso(y, m, d, hour);
      if (slot.ms < floorMs) continue;
      if (occupied.has(`${dateIso}#${hour}`)) continue;
      return slot.iso;
    }
  }
  return nowWibIso();
}

export function shiftDraftForRevision(drafts, id, nowIso = nowWibIso()) {
  const ordered = sortDraftsChronologically(drafts);
  const idx = ordered.findIndex((d) => d.id === id);
  if (idx === -1) return { drafts: ordered, target: null, promoted: null };

  const target = ordered[idx];
  const targetSlot = target.scheduledAt || target.autoPublishAt || nowIso;
  const targetMs = Date.parse(targetSlot);

  let promoted = null;
  for (let i = idx + 1; i < ordered.length; i += 1) {
    const cand = ordered[i];
    if (cand.status === 'pending_review' && (cand.scheduledAt || cand.autoPublishAt)) {
      promoted = cand;
      break;
    }
  }

  if (promoted) {
    const nextSlot = promoted.scheduledAt || promoted.autoPublishAt;
    promoted.scheduledAt = targetSlot;
    promoted.autoPublishAt = targetSlot;
    promoted.updatedAt = nowIso;

    target.scheduledAt = nextSlot;
    target.autoPublishAt = nextSlot;
    target.updatedAt = nowIso;
  } else {
    const baseMs = Number.isNaN(targetMs) ? Date.now() : Math.max(Date.now(), targetMs);
    const laterSlot = nextAvailableSlotWib(ordered, baseMs, id);
    target.scheduledAt = laterSlot;
    target.autoPublishAt = laterSlot;
    target.updatedAt = nowIso;
  }

  return {
    drafts: sortDraftsChronologically(ordered),
    target,
    promoted,
  };
}

function ghHeaders(token) {
  return {
    Accept: 'application/vnd.github+json',
    Authorization: `Bearer ${token}`,
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'khoharrohman-draft-api',
  };
}

async function loadDraftQueue({ owner, repo, token }) {
  const url = `https://api.github.com/repos/${owner}/${repo}/contents/${QUEUE_PATH}?ref=${encodeURIComponent(QUEUE_BRANCH)}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: ghHeaders(token),
    cache: 'no-store',
  });
  if (res.status === 404) {
    return {
      exists: false,
      sha: null,
      data: { updatedAt: null, drafts: [] },
    };
  }
  if (!res.ok) {
    console.error('loadDraftQueue failed:', res.status);
    throw new Error(`GitHub queue read failed (${res.status}).`);
  }
  const meta = await res.json();
  const decoded = Buffer.from(String(meta.content || '').replace(/\s+/g, ''), 'base64').toString('utf8');
  const data = decoded.trim() ? JSON.parse(decoded) : { updatedAt: null, drafts: [] };
  if (!Array.isArray(data.drafts)) data.drafts = [];
  return {
    exists: true,
    sha: meta.sha || null,
    data,
  };
}

async function saveDraftQueue({ owner, repo, token, sha, data, message }) {
  const url = `https://api.github.com/repos/${owner}/${repo}/contents/${QUEUE_PATH}`;
  const encoded = Buffer.from(`${JSON.stringify(data, null, 2)}\n`, 'utf8').toString('base64');
  const body = {
    message,
    content: encoded,
    branch: QUEUE_BRANCH,
    ...(sha ? { sha } : {}),
  };
  const res = await fetch(url, {
    method: 'PUT',
    headers: { ...ghHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    console.error('saveDraftQueue failed:', res.status);
    throw new Error(`GitHub queue write failed (${res.status}).`);
  }
  return res.json();
}

async function dispatchWorkflow({ owner, repo, token, eventType, clientPayload }) {
  const url = `https://api.github.com/repos/${owner}/${repo}/dispatches`;
  const res = await fetch(url, {
    method: 'POST',
    headers: { ...ghHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({
      event_type: eventType,
      client_payload: clientPayload,
    }),
  });
  if (!res.ok) {
    console.error('dispatchWorkflow failed:', eventType, res.status);
    throw new Error(`GitHub dispatch '${eventType}' failed (${res.status}).`);
  }
}

export async function OPTIONS() {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

function checkAuthAndConfig(request) {
  const apiKey = process.env.ARTICLE_API_KEY;
  const githubToken = process.env.GITHUB_TOKEN;
  if (!apiKey || !githubToken) {
    console.error('Missing ARTICLE_API_KEY or GITHUB_TOKEN for /api/drafts.');
    return {
      error: json(
        { ok: false, error: 'Server environment variables (ARTICLE_API_KEY / GITHUB_TOKEN) are not configured.' },
        503,
      ),
    };
  }
  const keyOk = verifyApiKeyHeader(request, apiKey);
  const signingSecret = process.env.SESSION_SECRET || apiKey;
  const session = verifySessionCookie(request, signingSecret, process.env.REVIEW_USERNAME || '');
  if (!keyOk && !session.valid) {
    return {
      error: json({ ok: false, error: 'Unauthorized: silakan login terlebih dahulu.' }, 401),
    };
  }
  return {
    owner: process.env.GITHUB_OWNER || 'khohar25',
    repo: process.env.GITHUB_REPO || 'portofolio',
    token: githubToken,
  };
}

export async function GET(request) {
  const ctx = checkAuthAndConfig(request);
  if (ctx.error) return ctx.error;

  try {
    const queue = await loadDraftQueue(ctx);
    return json({
      ok: true,
      serverTime: new Date().toISOString(),
      updatedAt: queue.data.updatedAt || null,
      total: queue.data.drafts.length,
      drafts: queue.data.drafts,
    });
  } catch (err) {
    console.error('GET /api/drafts error:', err);
    return json({ ok: false, error: err.message || 'Failed to load draft queue.' }, 502);
  }
}

export async function POST(request) {
  const ctx = checkAuthAndConfig(request);
  if (ctx.error) return ctx.error;

  let body;
  try {
    body = await request.json();
  } catch {
    return json({ ok: false, error: 'Invalid JSON body.' }, 400);
  }

  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    return json({ ok: false, error: 'Payload must be a JSON object.' }, 400);
  }

  const action = String(body.action || '').trim().toLowerCase();

  try {
    if (action === 'create') {
      const model = String(body.model || 'gemini-4-neon').trim().toLowerCase();
      if (!ALLOWED_MODELS.has(model)) {
        return json(
          { ok: false, error: `Model '${model}' is not allowed. Choose: gemini-4-neon, gemini-4-carbon, gemini-4-helium, gemini-helium, gemini-4-hydrogen.` },
          400,
        );
      }
      const kind = String(body.kind || 'auto').trim().toLowerCase();
      if (!['auto', 'nonfiksi', 'fiksi'].includes(kind)) {
        return json({ ok: false, error: "Field 'kind' must be 'auto', 'nonfiksi', or 'fiksi'." }, 400);
      }
      let rawCount = 1;
      let untilLimit = false;
      if (typeof body.count === 'string' && body.count.trim().toLowerCase() === 'limit') {
        rawCount = 'limit';
        untilLimit = true;
      } else if (body.count !== undefined && body.count !== null && body.count !== '') {
        rawCount = Number(body.count);
      }
      if (!untilLimit && (!Number.isInteger(rawCount) || rawCount < 1 || rawCount > 100)) {
        return json({ ok: false, error: "Field 'count' must be an integer between 1 and 100, or 'limit'." }, 400);
      }
      let scheduledAt = null;
      if (rawCount === 1 && !untilLimit && body.scheduledAt) {
        scheduledAt = normalizeWibIso(body.scheduledAt);
        if (!scheduledAt) {
          return json({ ok: false, error: "Field 'scheduledAt' must be a valid ISO date/time." }, 400);
        }
      }
      const category = typeof body.category === 'string' ? body.category.trim() : '';
      const topic = typeof body.topic === 'string' ? body.topic.trim() : '';

      const clientPayload = { kind, category, topic, model, count: rawCount, untilLimit };
      if (scheduledAt) clientPayload.scheduledAt = scheduledAt;

      await dispatchWorkflow({
        ...ctx,
        eventType: 'generate_draft',
        clientPayload,
      });

      return json({ ok: true, action: 'create', queued: true, count: rawCount, untilLimit, model }, 202);
    }

    if (action === 'submit') {
      const article = body.article && typeof body.article === 'object' ? body.article : null;
      const report = body.report && typeof body.report === 'object' ? body.report : {};
      const slug = typeof article?.slug === 'string' ? article.slug.trim() : '';
      if (!article || !slug || !article.title || !Array.isArray(article.paragraphs) || !article.paragraphs.length) {
        return json(
          { ok: false, error: "Field 'article' with valid slug, title, and paragraphs is required." },
          400,
        );
      }
      const queue = await loadDraftQueue(ctx);
      const nowIso = nowWibIso();
      const others = queue.data.drafts.filter((d) => d.id !== slug);
      let slotIso = null;
      if (body.scheduledAt) {
        slotIso = normalizeWibIso(body.scheduledAt);
        if (!slotIso) {
          return json({ ok: false, error: "Field 'scheduledAt' must be a valid ISO date/time." }, 400);
        }
      } else {
        slotIso = nextAvailableSlotWib(others, Date.now(), slug);
      }
      others.push({
        id: slug,
        status: 'pending_review',
        createdAt: nowIso,
        updatedAt: nowIso,
        scheduledAt: slotIso,
        autoPublishAt: slotIso,
        revisionCount: 0,
        revisionHistory: [],
        article,
        report,
      });
      queue.data.drafts = sortDraftsChronologically(others);
      queue.data.updatedAt = nowIso;
      await saveDraftQueue({
        ...ctx,
        sha: queue.sha,
        data: queue.data,
        message: `draft-queue: submit ${slug}`,
      });
      return json({ ok: true, action: 'submit', id: slug, scheduledAt: slotIso }, 201);
    }

    const id = typeof body.id === 'string' ? body.id.trim() : '';
    if (!id) {
      return json({ ok: false, error: "Field 'id' is required." }, 400);
    }

    const queue = await loadDraftQueue(ctx);
    const idx = queue.data.drafts.findIndex((d) => d.id === id);
    if (idx === -1) {
      return json({ ok: false, error: `Draft '${id}' not found.` }, 404);
    }
    const draft = queue.data.drafts[idx];
    const nowIso = nowWibIso();

    if (action === 'approve') {
      draft.status = 'publishing';
      draft.updatedAt = nowIso;
      queue.data.updatedAt = nowIso;
      await saveDraftQueue({
        ...ctx,
        sha: queue.sha,
        data: queue.data,
        message: `draft-queue: mark ${id} publishing`,
      });
      await dispatchWorkflow({
        ...ctx,
        eventType: 'approve_draft',
        clientPayload: { id },
      });
      return json(
        {
          ok: true,
          action: 'approve',
          id,
          status: 'publishing',
          articleUrl: `${SITE_URL}/artikel/${draft.article?.slug || id}.html`,
        },
        202,
      );
    }

    if (action === 'revise') {
      const notes = typeof body.notes === 'string' ? body.notes.trim() : '';
      if (!notes) {
        return json({ ok: false, error: "Field 'notes' is required for revision." }, 400);
      }
      const model = String(body.model || 'gemini-4-neon').trim().toLowerCase();
      if (!ALLOWED_MODELS.has(model)) {
        return json(
          { ok: false, error: `Model '${model}' is not allowed. Choose: gemini-4-neon, gemini-4-carbon, gemini-4-helium, gemini-helium, gemini-4-hydrogen.` },
          400,
        );
      }
      const shifted = shiftDraftForRevision(queue.data.drafts, id, nowIso);
      const targetDraft = shifted.target || draft;
      targetDraft.status = 'revising';
      targetDraft.lastRevisionNotes = notes;
      targetDraft.updatedAt = nowIso;
      queue.data.drafts = shifted.drafts;
      queue.data.updatedAt = nowIso;
      await saveDraftQueue({
        ...ctx,
        sha: queue.sha,
        data: queue.data,
        message: `draft-queue: mark ${id} revising and shift slot`,
      });
      await dispatchWorkflow({
        ...ctx,
        eventType: 'revise_draft',
        clientPayload: { id, notes, model },
      });
      return json(
        {
          ok: true,
          action: 'revise',
          id,
          status: 'revising',
          model,
          scheduledAt: targetDraft.scheduledAt,
          promotedId: shifted.promoted ? shifted.promoted.id : null,
          promotedTitle: shifted.promoted?.article?.title || null,
          promotedScheduledAt: shifted.promoted ? shifted.promoted.scheduledAt : null,
        },
        202,
      );
    }

    if (action === 'reschedule') {
      const scheduledAt = normalizeWibIso(body.scheduledAt);
      if (!scheduledAt) {
        return json({ ok: false, error: "Field 'scheduledAt' must be a valid ISO date/time." }, 400);
      }
      draft.scheduledAt = scheduledAt;
      draft.autoPublishAt = scheduledAt;
      draft.updatedAt = nowIso;
      queue.data.drafts = sortDraftsChronologically(queue.data.drafts);
      queue.data.updatedAt = nowIso;
      await saveDraftQueue({
        ...ctx,
        sha: queue.sha,
        data: queue.data,
        message: `draft-queue: reschedule ${id}`,
      });
      return json({ ok: true, action: 'reschedule', id, scheduledAt }, 200);
    }

    if (action === 'reject') {
      queue.data.drafts = queue.data.drafts.filter((d) => d.id !== id);
      queue.data.updatedAt = nowIso;
      await saveDraftQueue({
        ...ctx,
        sha: queue.sha,
        data: queue.data,
        message: `draft-queue: reject and remove ${id}`,
      });
      return json({ ok: true, action: 'reject', id, removed: true }, 200);
    }

    return json(
      { ok: false, error: "Unsupported 'action'. Allowed: create, submit, approve, revise, reschedule, reject." },
      400,
    );
  } catch (err) {
    console.error('POST /api/drafts error:', action, err);
    return json({ ok: false, error: err.message || 'Draft operation failed.' }, 502);
  }
}
