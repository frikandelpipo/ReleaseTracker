self.addEventListener("push", (event) => {
  let payload = {};

  try {
    payload = event.data ? event.data.json() : {};
  } catch (_) {
    payload = { body: event.data ? event.data.text() : "" };
  }

  const title = typeof payload.title === "string" && payload.title.trim()
    ? payload.title.trim()
    : "ReleasesTracker";

  const options = {
    body: typeof payload.body === "string" ? payload.body : "There is an update for one of your releases.",
    icon: "/favicon.png",
    badge: "/favicon.png",
    data: {
      url: typeof payload.url === "string" ? payload.url : "/"
    },
    tag: typeof payload.tag === "string" ? payload.tag : "releasestracker-update",
    renotify: false
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();

  event.waitUntil((async () => {
    let targetUrl = "/";

    try {
      const requestedUrl = new URL(
        event.notification.data && event.notification.data.url
          ? event.notification.data.url
          : "/",
        self.location.origin
      );
      if (requestedUrl.origin === self.location.origin) {
        targetUrl = requestedUrl.href;
      }
    } catch (_) {}

    const windows = await self.clients.matchAll({
      type: "window",
      includeUncontrolled: true
    });

    for (const client of windows) {
      if ("focus" in client) {
        await client.focus();
        if ("navigate" in client && client.url !== targetUrl) {
          await client.navigate(targetUrl);
        }
        return;
      }
    }

    if (self.clients.openWindow) {
      await self.clients.openWindow(targetUrl);
    }
  })());
});
