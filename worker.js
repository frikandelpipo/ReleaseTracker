export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/likes") {
      const headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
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
          ? [...new Set(rawKeys.split(",").map((k) => k.trim()).filter(Boolean))].slice(0, 120)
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

          // Anti-spam cooldown (10s per client IP + title key)
          const ip = request.headers.get("CF-Connecting-IP") || "anon";
          const encoder = new TextEncoder();
          const digest = await crypto.subtle.digest("SHA-256", encoder.encode(`${ip}:${key}`));
          const hashHex = [...new Uint8Array(digest)]
            .slice(0, 8)
            .map((b) => b.toString(16).padStart(2, "0"))
            .join("");
          const cdKey = `cd_${hashHex}`;
          const existingCd = await env.LIKES_KV.get(cdKey);
          if (existingCd) {
            const currentRaw = await env.LIKES_KV.get(key);
            const current = parseInt(currentRaw || "0", 10);
            const safeCurrent = Number.isFinite(current) && current > 0 ? current : 0;
            return new Response(
              JSON.stringify({ ok: true, kvConfigured: true, rateLimited: true, key, count: safeCurrent }),
              { status: 200, headers }
            );
          }

          const currentRaw = await env.LIKES_KV.get(key);
          const current = parseInt(currentRaw || "0", 10);
          const safeCurrent = Number.isFinite(current) && current > 0 ? current : 0;
          const nextCount = Math.max(0, safeCurrent + delta);

          await Promise.all([
            env.LIKES_KV.put(key, String(nextCount)),
            env.LIKES_KV.put(cdKey, "1", { expirationTtl: 10 }),
          ]);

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
