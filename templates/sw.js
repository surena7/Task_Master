/* TaskMaster service worker: shows reminder notifications sent by the server.
   Served from /sw.js so it can control the whole site. */
const ICON = "{{ icon_url }}";
const BADGE = "{{ badge_url }}";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
    let data = {};
    try {
        data = event.data ? event.data.json() : {};
    } catch (e) {
        data = { body: event.data ? event.data.text() : "" };
    }
    const title = data.title || "TaskMaster";
    event.waitUntil(
        self.registration.showNotification(title, {
            body: data.body || "",
            icon: ICON,
            badge: BADGE,
            tag: data.tag || "taskmaster",
            renotify: true,
            requireInteraction: false,
            data: { url: data.url || "/dashboard/" },
        })
    );
});

// Clicking the notification opens (or focuses) the task page.
self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const url = new URL(event.notification.data.url, self.location.origin).href;
    event.waitUntil(
        self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
            for (const win of windows) {
                if (win.url === url && "focus" in win) return win.focus();
            }
            for (const win of windows) {
                if ("navigate" in win && "focus" in win) return win.navigate(url).then((w) => w && w.focus());
            }
            return self.clients.openWindow(url);
        })
    );
});
