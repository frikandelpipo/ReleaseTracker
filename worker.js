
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


const VAPID_PUBLIC_KEY = "BL_Info3NH-yKyAhgM-d4RqBX4S_dN9_cXtC0Or8Y4n3MuWsAXpf1El-C2qucGnFisl31ebktDbw4z0D_nPrlCY";
const VAPID_SUBJECT = "https://releasestracker.com";

function bytesToBase64Url(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function base64UrlToBytes(value) {
  const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - base64.length % 4) % 4);
  const binary = atob(padded);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

function concatBytes(...arrays) {
  const length = arrays.reduce((sum, array) => sum + array.length, 0);
  const result = new Uint8Array(length);
  let offset = 0;
  for (const array of arrays) {
    result.set(array, offset);
    offset += array.length;
  }
  return result;
}

async function hmacSha256(keyBytes, data) {
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", key, data));
}

async function hkdfExtract(salt, inputKey) {
  return hmacSha256(salt.length ? salt : new Uint8Array(32), inputKey);
}

async function hkdfExpand(prk, info, length) {
  const blocks = [];
  let previous = new Uint8Array(0);
  let generated = 0;
  for (let counter = 1; generated < length; counter++) {
    previous = await hmacSha256(prk, concatBytes(previous, info, new Uint8Array([counter])));
    blocks.push(previous);
    generated += previous.length;
  }
  return concatBytes(...blocks).slice(0, length);
}

function pemlessUtf8(value) {
  return new TextEncoder().encode(value);
}

async function createVapidAuthorization(endpoint, env) {
  if (!env.VAPID_PRIVATE_KEY) throw new Error("VAPID_PRIVATE_KEY is not configured");
  const audience = new URL(endpoint).origin;
  const publicBytes = base64UrlToBytes(VAPID_PUBLIC_KEY);
  if (publicBytes.length !== 65 || publicBytes[0] !== 4) throw new Error("Invalid VAPID public key");
  const x = bytesToBase64Url(publicBytes.slice(1, 33));
  const y = bytesToBase64Url(publicBytes.slice(33, 65));
  const d = env.VAPID_PRIVATE_KEY.trim();
  const header = bytesToBase64Url(pemlessUtf8(JSON.stringify({ typ: "JWT", alg: "ES256" })));
  const claims = bytesToBase64Url(pemlessUtf8(JSON.stringify({
    aud: audience,
    exp: Math.floor(Date.now() / 1000) + 12 * 60 * 60,
    sub: VAPID_SUBJECT,
  })));
  const unsignedToken = header + "." + claims;
  const signingKey = await crypto.subtle.importKey(
    "jwk",
    { kty: "EC", crv: "P-256", x, y, d, ext: true, key_ops: ["sign"] },
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["sign"]
  );
  const signature = new Uint8Array(await crypto.subtle.sign(
    { name: "ECDSA", hash: "SHA-256" },
    signingKey,
    pemlessUtf8(unsignedToken)
  ));
  return "vapid t=" + unsignedToken + "." + bytesToBase64Url(signature) + ", k=" + VAPID_PUBLIC_KEY;
}

async function encryptPushPayload(subscription, payload) {
  const userPublic = base64UrlToBytes(subscription.p256dh);
  const authSecret = base64UrlToBytes(subscription.auth);
  if (userPublic.length !== 65 || authSecret.length < 16) throw new Error("Invalid subscription keys");

  const serverKeys = await crypto.subtle.generateKey(
    { name: "ECDH", namedCurve: "P-256" },
    true,
    ["deriveBits"]
  );
  const userKey = await crypto.subtle.importKey(
    "raw",
    userPublic,
    { name: "ECDH", namedCurve: "P-256" },
    false,
    []
  );
  const sharedSecret = new Uint8Array(await crypto.subtle.deriveBits(
    { name: "ECDH", public: userKey },
    serverKeys.privateKey,
    256
  ));
  const serverPublic = new Uint8Array(await crypto.subtle.exportKey("raw", serverKeys.publicKey));

  const keyInfo = concatBytes(
    pemlessUtf8("WebPush: info"),
    new Uint8Array([0]),
    userPublic,
    serverPublic
  );
  const authPrk = await hkdfExtract(authSecret, sharedSecret);
  const inputKey = await hkdfExpand(authPrk, keyInfo, 32);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const prk = await hkdfExtract(salt, inputKey);
  const cek = await hkdfExpand(prk, pemlessUtf8("Content-Encoding: aes128gcm").length
    ? concatBytes(pemlessUtf8("Content-Encoding: aes128gcm"), new Uint8Array([0]))
    : new Uint8Array(0), 16);
  const nonce = await hkdfExpand(prk, concatBytes(pemlessUtf8("Content-Encoding: nonce"), new Uint8Array([0])), 12);

  const aesKey = await crypto.subtle.importKey("raw", cek, "AES-GCM", false, ["encrypt"]);
  const plaintext = concatBytes(pemlessUtf8(JSON.stringify(payload)), new Uint8Array([2]));
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt(
    { name: "AES-GCM", iv: nonce, tagLength: 128 },
    aesKey,
    plaintext
  ));
  const recordSize = new Uint8Array([0, 0, 16, 0]);
  return concatBytes(salt, recordSize, new Uint8Array([serverPublic.length]), serverPublic, ciphertext);
}

async function sendWebPush(subscription, payload, env) {
  const body = await encryptPushPayload(subscription, payload);
  const authorization = await createVapidAuthorization(subscription.endpoint, env);
  return fetch(subscription.endpoint, {
    method: "POST",
    headers: {
      "Authorization": authorization,
      "Content-Encoding": "aes128gcm",
      "Content-Type": "application/octet-stream",
      "TTL": "86400",
      "Urgency": "normal",
    },
    body,
  });
}

async function handlePushTest(request, env) {
  const origin = request.headers.get("Origin");
  if (origin !== "https://releasestracker.com" && origin !== "https://www.releasestracker.com") {
    return jsonResponse({ ok: false, error: "Origin not allowed" }, 403);
  }
  const authorization = request.headers.get("Authorization") || "";
  const accessToken = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  const user = await getAuthenticatedUser(accessToken);
  if (!user) return jsonResponse({ ok: false, error: "Please sign in first" }, 401);

  try {
    const subscriptions = await supabaseRequest(
      env,
      "/rest/v1/push_subscriptions?user_id=eq." + encodeURIComponent(user.id) + "&select=id,endpoint,p256dh,auth"
    );
    if (!Array.isArray(subscriptions) || subscriptions.length === 0) {
      return jsonResponse({ ok: false, error: "No push subscription found for this account" }, 404);
    }
    const payload = {
      title: "ReleasesTracker test",
      body: "Browsermeldingen werken! Je ontvangt straks releasemeldingen voor je favorieten.",
      url: "https://releasestracker.com/",
      tag: "releasestracker-test",
    };
    const results = await Promise.all(subscriptions.map(async (subscription) => {
      try {
        const response = await sendWebPush(subscription, payload, env);
        if (response.status === 404 || response.status === 410) {
          await supabaseRequest(env, "/rest/v1/push_subscriptions?id=eq." + encodeURIComponent(subscription.id), { method: "DELETE" });
        }
        return { ok: response.ok, status: response.status };
      } catch (_) {
        return { ok: false, status: 0 };
      }
    }));
    const sent = results.filter((result) => result.ok).length;
    return jsonResponse({ ok: sent > 0, sent, total: results.length, results });
  } catch (_) {
    return jsonResponse({ ok: false, error: "Could not send test notification" }, 500);
  }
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
    console.error("ReleasesTracker push subscription save failed:", error?.message || error);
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

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/push/test" && request.method === "POST") {
      return handlePushTest(request, env);
    }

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
