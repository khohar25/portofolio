import {
  corsHeaders,
  createSessionToken,
  makeClearCookieHeader,
  makeSetCookieHeader,
  verifyLoginCredentials,
  verifySessionCookie,
} from '../lib/review-auth.mjs';

function json(data, status = 200, extraHeaders = {}) {
  return Response.json(data, {
    status,
    headers: {
      ...corsHeaders(),
      'Cache-Control': 'no-store',
      ...extraHeaders,
    },
  });
}

function getSigningSecret() {
  return process.env.SESSION_SECRET || process.env.ARTICLE_API_KEY || '';
}

function isLoginConfigured() {
  return Boolean(process.env.REVIEW_USERNAME && process.env.REVIEW_PASSWORD && getSigningSecret());
}

export async function OPTIONS() {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

export async function GET(request) {
  try {
    const signingSecret = getSigningSecret();
    const expectedUser = process.env.REVIEW_USERNAME || '';
    const session = verifySessionCookie(request, signingSecret, expectedUser);

    if (session.valid) {
      return json({
        ok: true,
        authenticated: true,
        username: session.username,
        loginConfigured: isLoginConfigured(),
      });
    }
    return json({
      ok: true,
      authenticated: false,
      loginConfigured: isLoginConfigured(),
    });
  } catch (err) {
    console.error('GET /api/auth error:', err);
    return json({ ok: false, error: 'Internal server error.' }, 500);
  }
}

export async function POST(request) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ ok: false, error: 'Invalid JSON body.' }, 400);
  }

  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    return json({ ok: false, error: 'Payload must be a JSON object.' }, 400);
  }

  if (body.action === 'logout') {
    return json(
      { ok: true, authenticated: false },
      200,
      { 'Set-Cookie': makeClearCookieHeader() },
    );
  }

  try {
    const signingSecret = getSigningSecret();
    const cred = verifyLoginCredentials(body.username, body.password);

    if (!signingSecret || !cred.configured) {
      console.error('Review login is not configured: missing REVIEW_USERNAME, REVIEW_PASSWORD, or signing secret.');
      return json(
        {
          ok: false,
          error: 'Login belum dikonfigurasi di server (isi REVIEW_USERNAME dan REVIEW_PASSWORD di Vercel).',
        },
        503,
      );
    }

    if (!cred.valid) {
      return json({ ok: false, error: 'Username atau kata sandi salah.' }, 401);
    }

    const token = createSessionToken(cred.username, signingSecret);
    return json(
      { ok: true, authenticated: true, username: cred.username },
      200,
      { 'Set-Cookie': makeSetCookieHeader(token) },
    );
  } catch (err) {
    console.error('POST /api/auth error:', err);
    return json({ ok: false, error: 'Internal server error.' }, 500);
  }
}

export async function DELETE() {
  return json(
    { ok: true, authenticated: false },
    200,
    { 'Set-Cookie': makeClearCookieHeader() },
  );
}
