const SITE_URL = 'https://khoharrohman.my.id';

function corsHeaders() {
  return {
    'Access-Control-Allow-Origin': process.env.CORS_ORIGIN || SITE_URL,
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, X-API-Key, Authorization',
  };
}

function jsonResponse(data, status = 200) {
  return Response.json(data, {
    status,
    headers: {
      ...corsHeaders(),
      'Cache-Control': 'no-store',
    },
  });
}

export async function OPTIONS() {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

export async function GET() {
  const owner = process.env.GITHUB_OWNER || 'khohar25';
  const repo = process.env.GITHUB_REPO || 'portofolio';
  const branch = process.env.GITHUB_BRANCH || 'main';
  const githubToken = process.env.GITHUB_TOKEN;

  try {
    let upstreamRes;
    if (githubToken) {
      const ghUrl = `https://api.github.com/repos/${owner}/${repo}/contents/berita.json?ref=${encodeURIComponent(branch)}`;
      upstreamRes = await fetch(ghUrl, {
        cache: 'no-store',
        headers: {
          Accept: 'application/vnd.github.raw+json',
          Authorization: `Bearer ${githubToken}`,
          'X-GitHub-Api-Version': '2022-11-28',
          'User-Agent': 'khoharrohman-article-api',
        },
      });
    } else {
      upstreamRes = await fetch(`${SITE_URL}/berita.json`, {
        cache: 'no-store',
        headers: {
          Accept: 'application/json',
          'User-Agent': 'khoharrohman-article-api',
        },
      });
    }

    if (!upstreamRes.ok) {
      console.error('articles upstream fetch failed:', upstreamRes.status);
      return jsonResponse(
        { ok: false, error: 'Failed to fetch article index.', status: upstreamRes.status },
        502,
      );
    }

    const data = await upstreamRes.json();
    const rawItems = Array.isArray(data?.items) ? data.items : [];
    const items = rawItems.map((item) => ({
      slug: item.slug,
      kind: item.kind,
      category: item.category,
      title: item.title,
      publishedAt: item.publishedAt,
      updatedAt: item.updatedAt || null,
      url: `${SITE_URL}/artikel/${item.slug}.html`,
    }));

    return jsonResponse({
      ok: true,
      updatedAt: data?.updatedAt || null,
      total: items.length,
      items,
    });
  } catch (err) {
    console.error('articles endpoint error:', err);
    return jsonResponse({ ok: false, error: 'Upstream article index unavailable.' }, 502);
  }
}
