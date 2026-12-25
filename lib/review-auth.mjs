import crypto from 'node:crypto';

export const COOKIE_NAME = 'khohar_review_session';
export const SESSION_TTL_SECONDS = 7 * 24 * 60 * 60;

export function corsHeaders() {
  return {
    'Access-Control-Allow-Origin': process.env.CORS_ORIGIN || 'https://khoharrohman.my.id',
    'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, X-API-Key, Authorization',
  };
}

function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest();
}

export function safeEqual(a, b) {
  return crypto.timingSafeEqual(sha256(a), sha256(b));
}

export function extractApiKey(request) {
  const headerKey = request.headers.get('x-api-key');
  if (headerKey && headerKey.trim()) return headerKey.trim();
  const authHeader = request.headers.get('authorization');
  if (authHeader) {
    const match = /^Bearer\s+(.+)$/i.exec(authHeader.trim());
    if (match && match[1].trim()) return match[1].trim();
  }
  return '';
}

export function verifyApiKeyHeader(request, expectedKey) {
  const providedKey = extractApiKey(request);
  if (!providedKey || !expectedKey) return false;
  return safeEqual(providedKey, expectedKey);
}

export function createSessionToken(username, signingSecret, ttlSeconds = SESSION_TTL_SECONDS) {
  const payload = {
    u: String(username),
    exp: Math.floor(Date.now() / 1000) + ttlSeconds,
  };
  const payloadB64 = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
  const sigB64 = crypto
    .createHmac('sha256', String(signingSecret))
    .update(payloadB64)
    .digest('base64url');
  return `${payloadB64}.${sigB64}`;
}

function parseCookieValue(cookieHeader, targetName) {
  if (!cookieHeader) return '';
  const parts = String(cookieHeader).split(';');
  for (const part of parts) {
    const idx = part.indexOf('=');
    if (idx === -1) continue;
    const name = part.slice(0, idx).trim();
    if (name === targetName) return part.slice(idx + 1).trim();
  }
  return '';
}

export function verifySessionCookie(request, signingSecret, expectedUsername = '') {
  if (!signingSecret) return { valid: false };
  const token = parseCookieValue(request.headers.get('cookie'), COOKIE_NAME);
  if (!token) return { valid: false };

  const dotIdx = token.indexOf('.');
  if (dotIdx <= 0) return { valid: false };

  const payloadB64 = token.slice(0, dotIdx);
  const sigB64 = token.slice(dotIdx + 1);
  if (!payloadB64 || !sigB64) return { valid: false };

  const expectedSig = crypto
    .createHmac('sha256', String(signingSecret))
    .update(payloadB64)
    .digest('base64url');

  if (!safeEqual(sigB64, expectedSig)) return { valid: false };

  try {
    const decoded = JSON.parse(Buffer.from(payloadB64, 'base64url').toString('utf8'));
    if (!decoded || typeof decoded.u !== 'string' || !Number.isFinite(decoded.exp)) {
      return { valid: false };
    }
    if (decoded.exp <= Math.floor(Date.now() / 1000)) {
      return { valid: false };
    }
    if (expectedUsername && !safeEqual(decoded.u, expectedUsername.trim())) {
      return { valid: false };
    }
    return { valid: true, username: decoded.u };
  } catch {
    return { valid: false };
  }
}

export function makeSetCookieHeader(token, maxAgeSeconds = SESSION_TTL_SECONDS) {
  return `${COOKIE_NAME}=${token}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${maxAgeSeconds}`;
}

export function makeClearCookieHeader() {
  return `${COOKIE_NAME}=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0`;
}

export function verifyLoginCredentials(username, password) {
  const expectedUser = process.env.REVIEW_USERNAME;
  const expectedPass = process.env.REVIEW_PASSWORD;
  if (!expectedUser || !expectedPass) {
    return { configured: false, valid: false, username: '' };
  }
  const cleanExpectedUser = expectedUser.trim();
  const userOk = safeEqual(String(username ?? '').trim(), cleanExpectedUser);
  const passOk = safeEqual(String(password ?? ''), expectedPass);
  return {
    configured: true,
    valid: Boolean(userOk && passOk),
    username: cleanExpectedUser,
  };
}
