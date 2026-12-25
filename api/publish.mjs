import crypto from 'node:crypto';

const SITE_URL = 'https://khoharrohman.my.id';
const MAX_IMAGE_BYTES = 3 * 1024 * 1024;
const MAX_DISPATCH_BYTES = 60000;
const ALLOWED_IMAGE_EXTS = new Set(['webp', 'jpg', 'jpeg', 'png']);
const SAFE_SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

const PAYLOAD_WHITELIST = [
  'kind',
  'category',
  'categoryEn',
  'title',
  'titleEn',
  'excerpt',
  'excerptEn',
  'slug',
  'publishedAt',
  'updatedAt',
  'body',
  'bodyEn',
  'paragraphs',
  'paragraphsEn',
  'sources',
  'image',
  'imageAlt',
  'imageAltEn',
  'imageCaption',
  'imageCaptionEn',
  'upsert',
];

function corsHeaders() {
  return {
    'Access-Control-Allow-Origin': process.env.CORS_ORIGIN || SITE_URL,
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, X-API-Key, Authorization',
  };
}

function json(data, status = 200) {
  return Response.json(data, {
    status,
    headers: {
      ...corsHeaders(),
      'Cache-Control': 'no-store',
    },
  });
}

function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest();
}

function extractApiKey(request) {
  const headerKey = request.headers.get('x-api-key');
  if (headerKey && headerKey.trim()) return headerKey.trim();

  const authHeader = request.headers.get('authorization');
  if (authHeader) {
    const match = /^Bearer\s+(.+)$/i.exec(authHeader.trim());
    if (match && match[1].trim()) return match[1].trim();
  }
  return '';
}

function verifyApiKey(request, expectedKey) {
  const providedKey = extractApiKey(request);
  if (!providedKey || !expectedKey) return false;
  return crypto.timingSafeEqual(sha256(providedKey), sha256(expectedKey));
}

function slugify(text) {
  const cleaned = String(text || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  if (cleaned) return cleaned;
  const wibDate = new Date(Date.now() + 7 * 60 * 60 * 1000).toISOString().slice(0, 10);
  return `artikel-${wibDate}`;
}

function validateSlug(rawSlug, title) {
  if (rawSlug === undefined || rawSlug === null || (typeof rawSlug === 'string' && !rawSlug.trim())) {
    return slugify(title);
  }
  if (typeof rawSlug !== 'string') {
    throw new Error("Field 'slug' must be a string.");
  }
  const candidate = rawSlug.trim().toLowerCase();
  if (candidate.includes('/') || candidate.includes('\\') || candidate.includes('..')) {
    throw new Error("Invalid 'slug': path separators or '..' are not allowed.");
  }
  const sanitized = candidate
    .replace(/[^a-z0-9-]+/g, '-')
    .replace(/-{2,}/g, '-')
    .replace(/^-+|-+$/g, '');
  if (!sanitized || !SAFE_SLUG_RE.test(sanitized)) {
    throw new Error("Invalid 'slug': must contain lowercase letters, digits, or hyphens.");
  }
  return sanitized;
}

function validateIsoDate(value, fieldName) {
  if (typeof value !== 'string' || !ISO_DATE_RE.test(value.trim())) {
    throw new Error(`Field '${fieldName}' must use YYYY-MM-DD format.`);
  }
  const cleaned = value.trim();
  const parsed = new Date(`${cleaned}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== cleaned) {
    throw new Error(`Field '${fieldName}' is not a valid calendar date.`);
  }
  return cleaned;
}

function validateLocalImagePath(pathValue) {
  if (typeof pathValue !== 'string' || !pathValue.trim()) {
    throw new Error("Field 'image' must be a non-empty string.");
  }
  const cleaned = pathValue.trim().replace(/\\/g, '/');
  if (cleaned.startsWith('/') || cleaned.split('/').includes('..')) {
    throw new Error("Invalid 'image': must be a relative path inside artikel/images/.");
  }
  if (!cleaned.startsWith('artikel/images/')) {
    throw new Error("Invalid 'image': must start with 'artikel/images/'.");
  }
  return cleaned;
}

function parseAndValidateImageBase64(rawB64, rawExt) {
  if (typeof rawB64 !== 'string' || !rawB64.trim()) {
    throw new Error("Field 'imageBase64' must be a non-empty base64 string.");
  }
  let dataStr = rawB64.trim();
  let ext = typeof rawExt === 'string' && rawExt.trim()
    ? rawExt.trim().toLowerCase().replace(/^\./, '')
    : 'webp';

  if (dataStr.startsWith('data:')) {
    const match = /^data:image\/([a-zA-Z0-9+.-]+);base64,([\s\S]+)$/.exec(dataStr);
    if (!match) {
      throw new Error("Invalid data URI format in 'imageBase64'.");
    }
    let mimeExt = match[1].toLowerCase();
    if (mimeExt === 'jpeg') mimeExt = 'jpg';
    if (rawExt === undefined || rawExt === null || rawExt === '') {
      ext = mimeExt;
    }
    dataStr = match[2];
  }

  if (!ALLOWED_IMAGE_EXTS.has(ext)) {
    throw new Error(`Unsupported 'imageExt' '${ext}'. Allowed: jpg, jpeg, png, webp.`);
  }

  const compact = dataStr.replace(/\s+/g, '');
  if (!compact || !/^[A-Za-z0-9+/]+={0,2}$/.test(compact) || compact.length % 4 !== 0) {
    throw new Error("Invalid base64 encoding in 'imageBase64'.");
  }

  const imageBuffer = Buffer.from(compact, 'base64');
  if (!imageBuffer.length) {
    throw new Error("Decoded 'imageBase64' is empty.");
  }
  if (imageBuffer.length > MAX_IMAGE_BYTES) {
    throw new Error('Decoded image exceeds maximum allowed size of 3 MB.');
  }

  return { cleanBase64: imageBuffer.toString('base64'), ext };
}

function validateSources(rawSources) {
  if (rawSources === undefined || rawSources === null) return;
  if (!Array.isArray(rawSources)) {
    throw new Error("Field 'sources' must be an array of objects.");
  }
  for (let i = 0; i < rawSources.length; i += 1) {
    const src = rawSources[i];
    if (!src || typeof src !== 'object' || Array.isArray(src)) {
      throw new Error(`Source entry at index ${i} must be an object.`);
    }
    if (typeof src.label !== 'string' || !src.label.trim()) {
      throw new Error(`Source entry at index ${i} needs a non-empty 'label'.`);
    }
    if (src.url !== undefined && src.url !== null) {
      if (typeof src.url !== 'string' || !/^https?:\/\//.test(src.url.trim())) {
        throw new Error(`Source entry at index ${i} has invalid 'url'.`);
      }
    }
    if (src.labelEn !== undefined && src.labelEn !== null) {
      if (typeof src.labelEn !== 'string' || !src.labelEn.trim()) {
        throw new Error(`Source entry at index ${i} has invalid 'labelEn'.`);
      }
    }
  }
}

async function uploadImageToGitHub({ owner, repo, branch, token, imgPath, cleanBase64, slug }) {
  const apiUrl = `https://api.github.com/repos/${owner}/${repo}/contents/${imgPath}`;
  const headers = {
    Accept: 'application/vnd.github+json',
    Authorization: `Bearer ${token}`,
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'khoharrohman-article-api',
  };

  let existingSha;
  const checkRes = await fetch(`${apiUrl}?ref=${encodeURIComponent(branch)}`, {
    method: 'GET',
    headers,
    cache: 'no-store',
  });
  if (checkRes.ok) {
    const existing = await checkRes.json();
    if (existing && typeof existing.sha === 'string') {
      existingSha = existing.sha;
    }
  } else if (checkRes.status !== 404) {
    console.error('GitHub image lookup failed:', checkRes.status, imgPath);
    return { ok: false, status: checkRes.status, stage: 'lookup' };
  }

  const putBody = {
    message: `content: upload cover image for ${slug} [skip ci]`,
    content: cleanBase64,
    branch,
    ...(existingSha ? { sha: existingSha } : {}),
  };

  const putRes = await fetch(apiUrl, {
    method: 'PUT',
    headers: { ...headers, 'Content-Type': 'application/json' },
    body: JSON.stringify(putBody),
  });

  if (!putRes.ok) {
    console.error('GitHub image upload failed:', putRes.status, imgPath);
    return { ok: false, status: putRes.status, stage: 'upload' };
  }

  return { ok: true };
}

export async function OPTIONS() {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

export async function GET() {
  return json({
    ok: true,
    endpoint: 'POST /api/publish',
    auth: 'Header X-API-Key atau Authorization: Bearer <ARTICLE_API_KEY>',
    requiredFields: ['kind', 'category', 'title', 'excerpt', 'body atau paragraphs'],
    optionalFields: [
      'slug',
      'publishedAt',
      'updatedAt',
      'categoryEn',
      'titleEn',
      'excerptEn',
      'bodyEn',
      'paragraphsEn',
      'sources',
      'image',
      'imageBase64',
      'imageExt',
      'imageAlt',
      'imageAltEn',
      'imageCaption',
      'imageCaptionEn',
      'upsert',
    ],
  });
}

export async function POST(request) {
  const apiKey = process.env.ARTICLE_API_KEY;
  const githubToken = process.env.GITHUB_TOKEN;
  const owner = process.env.GITHUB_OWNER || 'khohar25';
  const repo = process.env.GITHUB_REPO || 'portofolio';
  const branch = process.env.GITHUB_BRANCH || 'main';

  if (!apiKey || !githubToken) {
    console.error('Missing required environment variables: ARTICLE_API_KEY and/or GITHUB_TOKEN.');
    return json(
      { ok: false, error: 'Server environment variables (ARTICLE_API_KEY / GITHUB_TOKEN) are not configured.' },
      503,
    );
  }

  if (!verifyApiKey(request, apiKey)) {
    return json({ ok: false, error: 'Unauthorized: invalid or missing API key.' }, 401);
  }

  let payload;
  try {
    payload = await request.json();
  } catch {
    return json({ ok: false, error: 'Invalid JSON body.' }, 400);
  }

  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return json({ ok: false, error: 'Payload must be a JSON object.' }, 400);
  }

  let kind;
  let category;
  let title;
  let excerpt;
  let slug;
  let validatedImagePath = null;
  let imageUpload = null;
  let publishedAt;
  let updatedAt;

  try {
    kind = String(payload.kind ?? '').trim().toLowerCase();
    if (kind !== 'nonfiksi' && kind !== 'fiksi') {
      throw new Error("Field 'kind' is required and must be 'nonfiksi' or 'fiksi'.");
    }

    if (typeof payload.category !== 'string' || !payload.category.trim()) {
      throw new Error("Field 'category' is required and must be a non-empty string.");
    }
    category = payload.category.trim();

    if (typeof payload.title !== 'string' || !payload.title.trim()) {
      throw new Error("Field 'title' is required and must be a non-empty string.");
    }
    title = payload.title.trim();

    if (typeof payload.excerpt !== 'string' || !payload.excerpt.trim()) {
      throw new Error("Field 'excerpt' is required and must be a non-empty string.");
    }
    excerpt = payload.excerpt.trim();

    const hasParagraphs = Array.isArray(payload.paragraphs) && payload.paragraphs.length > 0;
    const hasBody = typeof payload.body === 'string' && payload.body.trim().length > 0;
    if (!hasParagraphs && !hasBody) {
      throw new Error("Either non-empty 'paragraphs' array or non-empty 'body' string is required.");
    }

    slug = validateSlug(payload.slug, title);

    if (payload.publishedAt !== undefined && payload.publishedAt !== null && payload.publishedAt !== '') {
      publishedAt = validateIsoDate(payload.publishedAt, 'publishedAt');
    }
    if (payload.updatedAt !== undefined && payload.updatedAt !== null && payload.updatedAt !== '') {
      updatedAt = validateIsoDate(payload.updatedAt, 'updatedAt');
    }

    if (payload.upsert !== undefined && typeof payload.upsert !== 'boolean') {
      throw new Error("Field 'upsert' must be a boolean.");
    }

    validateSources(payload.sources);

    if (payload.imageBase64 !== undefined && payload.imageBase64 !== null && payload.imageBase64 !== '') {
      imageUpload = parseAndValidateImageBase64(payload.imageBase64, payload.imageExt);
      validatedImagePath = `artikel/images/${slug}.${imageUpload.ext}`;
    } else if (payload.image !== undefined && payload.image !== null && payload.image !== '') {
      validatedImagePath = validateLocalImagePath(payload.image);
    }
  } catch (err) {
    return json({ ok: false, error: err.message }, 400);
  }

  const clientPayload = {};
  for (const key of PAYLOAD_WHITELIST) {
    if (payload[key] !== undefined && payload[key] !== null) {
      clientPayload[key] = payload[key];
    }
  }
  clientPayload.kind = kind;
  clientPayload.category = category;
  clientPayload.title = title;
  clientPayload.excerpt = excerpt;
  clientPayload.slug = slug;
  if (publishedAt) clientPayload.publishedAt = publishedAt;
  else delete clientPayload.publishedAt;
  if (updatedAt) clientPayload.updatedAt = updatedAt;
  else delete clientPayload.updatedAt;

  if (validatedImagePath) {
    clientPayload.image = validatedImagePath;
    if (typeof payload.imageAlt !== 'string' || !payload.imageAlt.trim()) {
      clientPayload.imageAlt = title;
    } else {
      clientPayload.imageAlt = payload.imageAlt.trim();
    }
  }

  const dispatchBytes = Buffer.byteLength(JSON.stringify(clientPayload), 'utf8');
  if (dispatchBytes > MAX_DISPATCH_BYTES) {
    return json(
      {
        ok: false,
        error: 'Article payload exceeds 60 KB dispatch limit. Shorten body text or upload images via imageBase64.',
      },
      413,
    );
  }

  try {
    if (imageUpload) {
      const uploadRes = await uploadImageToGitHub({
        owner,
        repo,
        branch,
        token: githubToken,
        imgPath: validatedImagePath,
        cleanBase64: imageUpload.cleanBase64,
        slug,
      });
      if (!uploadRes.ok) {
        return json(
          {
            ok: false,
            error: `GitHub image ${uploadRes.stage} failed.`,
            status: uploadRes.status,
          },
          502,
        );
      }
    }

    const dispatchUrl = `https://api.github.com/repos/${owner}/${repo}/dispatches`;
    const ghRes = await fetch(dispatchUrl, {
      method: 'POST',
      headers: {
        Accept: 'application/vnd.github+json',
        Authorization: `Bearer ${githubToken}`,
        'X-GitHub-Api-Version': '2022-11-28',
        'Content-Type': 'application/json',
        'User-Agent': 'khoharrohman-article-api',
      },
      body: JSON.stringify({
        event_type: 'publish_article',
        client_payload: clientPayload,
      }),
    });

    if (!ghRes.ok) {
      console.error('GitHub dispatch failed:', ghRes.status, slug);
      return json({ ok: false, error: 'GitHub dispatch failed.', status: ghRes.status }, 502);
    }

    return json(
      {
        ok: true,
        queued: true,
        slug,
        articleUrl: `${SITE_URL}/artikel/${slug}.html`,
        archiveUrl: `${SITE_URL}/artikel/`,
        message: 'Artikel diterima dan sedang dipublikasikan otomatis ke khoharrohman.my.id.',
      },
      202,
    );
  } catch (err) {
    console.error('publish endpoint error:', err);
    return json({ ok: false, error: 'Internal server error while publishing article.' }, 502);
  }
}
