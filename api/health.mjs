function corsHeaders() {
  return {
    'Access-Control-Allow-Origin': process.env.CORS_ORIGIN || 'https://khoharrohman.my.id',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, X-API-Key, Authorization',
  };
}

export async function OPTIONS() {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

export async function GET() {
  try {
    const owner = process.env.GITHUB_OWNER || 'khohar25';
    const repo = process.env.GITHUB_REPO || 'portofolio';
    const configured = Boolean(process.env.ARTICLE_API_KEY && process.env.GITHUB_TOKEN);

    return Response.json(
      {
        ok: true,
        service: 'khoharrohman-article-api',
        configured,
        repo: `${owner}/${repo}`,
        endpoints: {
          health: 'GET /api/health',
          articles: 'GET /api/articles',
          publish: 'POST /api/publish',
        },
      },
      {
        status: 200,
        headers: {
          ...corsHeaders(),
          'Cache-Control': 'no-store',
        },
      },
    );
  } catch (err) {
    console.error('health endpoint error:', err);
    return Response.json(
      { ok: false, error: 'Internal server error.' },
      {
        status: 500,
        headers: {
          ...corsHeaders(),
          'Cache-Control': 'no-store',
        },
      },
    );
  }
}
