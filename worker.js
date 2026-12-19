
const SUPABASE_URL = "https://xjixxnjndqrgvvieunlv.supabase.co";
const SUPABASE_PUBLISHABLE_KEY = "sb_publishable_Ngp50C3_8hW7OmD6W5f3vg_PuRONudH";

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function isAllowedPushEndpoint(value) {
  try {
    const endpoint = new URL(value);
    if (endpoint.protocol !== "https:") return false;
    const host = endpoint.hostname.toLowerCase();
    return (
      host === "fcm.googleapis.com" ||
      host.endsWith(".push.services.mozilla.com") ||
      host === "web.push.apple.com" ||
      host.endsWith(".notify.windows.com")
    );
  } catch (_) {
    return false;
  }
}

function validFavoriteItems(items) {
  if (!Array.isArray(items) || items.length > 200) return null;
  const unique = new Map();
  for (const item of items) {
    const tmdbId = Number(item?.tmdb_id);
    const mediaType = item?.media_type;
    if (!Number.isSafeInteger(tmdbId) || tmdbId <= 0) return null;
    if (mediaType !== "movie" && mediaType !== "tv") return null;
    unique.set(mediaType + "_" + tmdbId, { tmdb_id: tmdbId, media_type: mediaType });
  }
  return [...unique.values()];
}

async function supabaseRequest(env, path, options = {}) {
  if (!env.SUPABASE_SECRET_KEY) {
    throw new Error("Supabase server secret is not configured");
  }
  const response = await fetch(SUPABASE_URL + path, {
    ...options,
    headers: {
      "apikey": env.SUPABASE_SECRET_KEY,
      "Authorization": "Bearer " + env.SUPABASE_SECRET_KEY,
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  const text = await response.text();
  if (!response.ok) {
    throw new Error("Supabase request failed (" + response.status + "): " + text.slice(0, 300));
  }
  return text ? JSON.parse(text) : null;
}

async function getAuthenticatedUser(accessToken) {
  if (typeof accessToken !== "string" || accessToken.length < 20 || accessToken.length > 5000) {
    return null;
  }
  const response = await fetch(SUPABASE_URL + "/auth/v1/user", {
    headers: {
      "apikey": SUPABASE_PUBLISHABLE_KEY,
      "Authorization": "Bearer " + accessToken,
    },
  });
  if (!response.ok) return null;
  const user = await response.json();
  return user && typeof user.id === "string" ? user : null;
}

async function handlePushSubscribe(request, env) {
  const origin = request.headers.get("Origin");
  if (origin !== "https://releasestracker.com" && origin !== "https://www.releasestracker.com") {
    return jsonResponse({ ok: false, error: "Origin not allowed" }, 403);
  }
  const length = Number(request.headers.get("Content-Length") || 0);
  if (length > 32000) return jsonResponse({ ok: false, error: "Request too large" }, 413);

  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ ok: false, error: "Invalid JSON" }, 400);
  }

  const endpoint = typeof body.endpoint === "string" ? body.endpoint : "";
  const p256dh = typeof body.keys?.p256dh === "string" ? body.keys.p256dh : "";
  const auth = typeof body.keys?.auth === "string" ? body.keys.auth : "";
  const items = validFavoriteItems(body.items || []);
  if (!isAllowedPushEndpoint(endpoint) || p256dh.length < 20 || p256dh.length > 200 ||
      auth.length < 10 || auth.length > 100 || !items) {
    return jsonResponse({ ok: false, error: "Invalid push subscription data" }, 400);
  }

  const user = body.accessToken ? await getAuthenticatedUser(body.accessToken) : null;
  if (body.accessToken && !user) {
    return jsonResponse({ ok: false, error: "Sign-in session could not be verified" }, 401);
  }

  try {
    const rows = await supabaseRequest(
      env,
      "/rest/v1/push_subscriptions?on_conflict=endpoint",
      {
        method: "POST",
        headers: { "Prefer": "resolution=merge-duplicates,return=representation" },
        body: JSON.stringify([{
          endpoint,
          p256dh,
          auth,
          user_id: user?.id || null,
          updated_at: new Date().toISOString(),
        }]),
      }
    );
    const subscriptionId = rows?.[0]?.id;
    if (!subscriptionId) throw new Error("Supabase did not return a subscription ID");

    // Signed-in users use the canonical favorites table. Guest favorites are stored
    // separately because they do not have an account.
    await supabaseRequest(
      env,
      "/rest/v1/push_subscription_items?subscription_id=eq." + encodeURIComponent(subscriptionId),
      { method: "DELETE" }
    );
    if (!user && items.length) {
      await supabaseRequest(env, "/rest/v1/push_subscription_items", {
        method: "POST",
        body: JSON.stringify(items.map((item) => ({ subscription_id: subscriptionId, ...item }))),
      });
    }
    return jsonResponse({ ok: true, linkedToAccount: Boolean(user) });
  } catch (error) {
    return jsonResponse({ ok: false, error: "Could not save push subscription" }, 500);
  }
}

async function handlePushUnsubscribe(request, env) {
  const origin = request.headers.get("Origin");
  if (origin !== "https://releasestracker.com" && origin !== "https://www.releasestracker.com") {
    return jsonResponse({ ok: false, error: "Origin not allowed" }, 403);
  }
  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ ok: false, error: "Invalid JSON" }, 400);
  }
  const endpoint = typeof body.endpoint === "string" ? body.endpoint : "";
  if (!isAllowedPushEndpoint(endpoint)) {
    return jsonResponse({ ok: false, error: "Invalid push endpoint" }, 400);
  }
  try {
    await supabaseRequest(
      env,
      "/rest/v1/push_subscriptions?endpoint=eq." + encodeURIComponent(endpoint),
      { method: "DELETE" }
    );
    return jsonResponse({ ok: true });
  } catch (_) {
    return jsonResponse({ ok: false, error: "Could not remove push subscription" }, 500);
  }
}
\nexport default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/push/subscribe" && request.method === "POST") {
      return handlePushSubscribe(request, env);
    }

    if (url.pathname === "/api/push/unsubscribe" && request.method === "POST") {
      return handlePushUnsubscribe(request, env);
    }

    if (url.pathname === "/api/location") {
      return new Response(
        JSON.stringify({ country: request.cf?.country || null }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
          },
        }
      );
    }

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
