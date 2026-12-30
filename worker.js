
export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Consolidate www and plain HTTP requests onto the canonical HTTPS host.
    const hostname = url.hostname.toLowerCase();
    if (
      hostname === "www.releasestracker.com" ||
      (hostname === "releasestracker.com" && url.protocol === "http:")
    ) {
      url.hostname = "releasestracker.com";
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    if (url.pathname === "/api/location") {
      return new Response(
        JSON.stringify({ country: request.cf?.country || null }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex",
          },
        }
      );
    }

    if (url.pathname === "/api/likes") {
      const headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Robots-Tag": "noindex",
      };

      if (!env.LIKES_KV) {
        return new Response(
          JSON.stringify({ ok: false, kvConfigured: false, counts: {} }),
          { status: 200, headers }
        );
      }

      if (request.method === "GET") {
        const rawKeys = (url.searchParams.get("keys") || "").trim();
        const keys = rawKeys
          ? [...new Set(
              rawKeys
                .split(",")
                .map((k) => k.trim())
                .filter((key) => /^(movie|tv)_[0-9]+$/.test(key))
            )].slice(0, 120)
          : [];

        const counts = {};
        await Promise.all(
          keys.map(async (key) => {
            const val = await env.LIKES_KV.get(key);
            const num = parseInt(val || "0", 10);
            counts[key] = Number.isFinite(num) && num > 0 ? num : 0;
          })
        );

        return new Response(
          JSON.stringify({ ok: true, kvConfigured: true, counts }),
          { status: 200, headers }
        );
      }

      if (request.method === "POST") {
        try {
          const body = await request.json();
          const key = typeof body.key === "string" ? body.key.trim() : "";
          const delta = body.delta === -1 ? -1 : 1;

          if (!/^(movie|tv)_[0-9]+$/.test(key)) {
            return new Response(
              JSON.stringify({ ok: false, error: "Invalid key" }),
              { status: 400, headers }
            );
          }

          const currentRaw = await env.LIKES_KV.get(key);
          const current = parseInt(currentRaw || "0", 10);
          const safeCurrent = Number.isFinite(current) && current > 0 ? current : 0;
          const nextCount = Math.max(0, safeCurrent + delta);

          await env.LIKES_KV.put(key, String(nextCount));

          return new Response(
            JSON.stringify({ ok: true, kvConfigured: true, key, count: nextCount }),
            { status: 200, headers }
          );
        } catch (_) {
          return new Response(
            JSON.stringify({ ok: false, error: "Bad request" }),
            { status: 400, headers }
          );
        }
      }

      return new Response(JSON.stringify({ ok: false, error: "Method not allowed" }), {
        status: 405,
        headers,
      });
    }

    return env.ASSETS.fetch(request);
  },
};
