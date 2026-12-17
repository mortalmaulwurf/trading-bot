"use strict";

// Neue Version übernimmt sofort, damit der Browser nicht auf einer alten Oberfläche hängen bleibt.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data?.text() ?? "" };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Marktradar", {
      body: data.body || "",
      icon: "/icon-192.png",
      lang: "de",
      tag: data.tag || data.url || "marktradar",
      data: { url: data.url || "/" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      const open = clients.find((client) => client.url.startsWith(self.location.origin));
      if (open) {
        return open.navigate(target).then((client) => (client || open).focus());
      }
      return self.clients.openWindow(target);
    }),
  );
});
