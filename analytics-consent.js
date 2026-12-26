(() => {
  "use strict";

  const MEASUREMENT_ID = "G-734ZXP14W0";
  const CONSENT_STORAGE_KEY = "releasestrackers_cookie_consent_v1";
  let consent = null;

  try {
    consent = window.localStorage.getItem(CONSENT_STORAGE_KEY);
  } catch (error) {
    // If browser storage is unavailable, require a fresh in-page choice.
  }

  const style = document.createElement("style");
  style.textContent = `
    .rt-cookie-hidden { display: none !important; }
    #rt-cookie-banner {
      position: fixed; left: 16px; right: 16px; bottom: 16px; z-index: 99999;
      max-width: 720px; margin: 0 auto; padding: 16px;
      border: 1px solid rgba(113,128,150,.7); border-radius: 16px;
      background: rgba(18,22,32,.97); color: #e5e7eb;
      box-shadow: 0 18px 48px rgba(0,0,0,.4);
      font: 13px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;
      backdrop-filter: blur(12px);
    }
    #rt-cookie-banner .rt-cookie-row {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
    }
    #rt-cookie-banner .rt-cookie-title { margin: 0 0 4px; color: #fff; font-weight: 750; }
    #rt-cookie-banner .rt-cookie-copy { margin: 0; color: #cbd5e1; font-size: 12px; }
    #rt-cookie-banner .rt-cookie-actions { display: flex; flex-shrink: 0; gap: 8px; }
    #rt-cookie-banner button, #rt-cookie-settings {
      border-radius: 8px; padding: 8px 11px; cursor: pointer;
      font: 600 12px system-ui,-apple-system,"Segoe UI",sans-serif;
    }
    #rt-cookie-banner .rt-cookie-reject {
      border: 1px solid #475569; background: #111827; color: #e2e8f0;
    }
    #rt-cookie-banner .rt-cookie-accept {
      border: 1px solid #7dd3fc; background: #7dd3fc; color: #082f49;
    }
    #rt-cookie-settings {
      position: fixed; left: 12px; bottom: 12px; z-index: 99998;
      border: 1px solid #475569; background: rgba(18,22,32,.96); color: #cbd5e1;
      box-shadow: 0 4px 16px rgba(0,0,0,.25);
    }
    @media (max-width: 620px) {
      #rt-cookie-banner .rt-cookie-row { align-items: stretch; flex-direction: column; gap: 12px; }
      #rt-cookie-banner .rt-cookie-actions { justify-content: flex-end; }
    }
  `;
  document.head.appendChild(style);

  const banner = document.createElement("section");
  banner.id = "rt-cookie-banner";
  banner.setAttribute("role", "dialog");
  banner.setAttribute("aria-label", "Privacy and cookie settings");
  banner.className = "rt-cookie-hidden";
  banner.innerHTML = `
    <div class="rt-cookie-row">
      <div>
        <p class="rt-cookie-title">Privacy &amp; Cookies (GDPR)</p>
        <p class="rt-cookie-copy">We use functional browser storage for favorites and calendar preferences. With your consent, Google Analytics 4 measures visits and page usage. Affiliate links and future ads may also use tracking technologies.</p>
      </div>
      <div class="rt-cookie-actions">
        <button type="button" class="rt-cookie-reject">Functional only</button>
        <button type="button" class="rt-cookie-accept">Accept all</button>
      </div>
    </div>
  `;
  document.body.appendChild(banner);

  const settings = document.createElement("button");
  settings.id = "rt-cookie-settings";
  settings.type = "button";
  settings.textContent = "Cookie settings";
  settings.className = "rt-cookie-hidden";
  document.body.appendChild(settings);

  function loadGoogleAnalytics() {
    if (window.releasestrackersGaLoaded) return;
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function() { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", MEASUREMENT_ID);
    const script = document.createElement("script");
    script.async = true;
    script.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(MEASUREMENT_ID);
    document.head.appendChild(script);
    window.releasestrackersGaLoaded = true;
  }

  function applyConsent(mode) {
    consent = mode;
    try {
      window.localStorage.setItem(CONSENT_STORAGE_KEY, mode);
    } catch (error) {
      // The choice remains active for this page view if storage is unavailable.
    }
    window.releasestrackersTrackingAllowed = mode === "all";
    banner.classList.add("rt-cookie-hidden");
    settings.classList.remove("rt-cookie-hidden");

    if (mode === "all") {
      loadGoogleAnalytics();
    } else if (typeof window.gtag === "function") {
      window.gtag("consent", "update", { analytics_storage: "denied" });
    }
  }

  banner.querySelector(".rt-cookie-reject").addEventListener("click", () => applyConsent("functional"));
  banner.querySelector(".rt-cookie-accept").addEventListener("click", () => applyConsent("all"));
  settings.addEventListener("click", () => {
    banner.classList.remove("rt-cookie-hidden");
    settings.classList.add("rt-cookie-hidden");
  });

  window.releasestrackersTrackingAllowed = consent === "all";
  if (consent === "all") {
    loadGoogleAnalytics();
    settings.classList.remove("rt-cookie-hidden");
  } else if (consent === "functional") {
    settings.classList.remove("rt-cookie-hidden");
  } else {
    banner.classList.remove("rt-cookie-hidden");
  }
})();
