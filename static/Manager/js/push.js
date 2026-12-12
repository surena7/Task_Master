/* TaskMaster device notifications (Web Push).
 *
 * window.TaskMasterPush.enable()  – ask permission and register this device
 * window.TaskMasterPush.disable() – stop reminders on this device
 * window.TaskMasterPush.test()    – send a test notification to all your devices
 *
 * Elements with [data-push-widget] get live status + buttons;
 * an element with [data-push-prompt] is shown when this device isn't set up yet.
 */
(function () {
    "use strict";

    const config = document.querySelector('meta[name="taskmaster-push"]');
    if (!config) return;
    const PUBLIC_KEY = config.dataset.publicKey || "";
    const URLS = {
        subscribe: config.dataset.subscribeUrl,
        unsubscribe: config.dataset.unsubscribeUrl,
        test: config.dataset.testUrl,
        sw: "/sw.js",
    };

    const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
    const isIOS = /iPhone|iPad|iPod/.test(navigator.userAgent);
    const isStandalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    const secure = window.isSecureContext;

    function csrfToken() {
        const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : "";
    }

    async function post(url, body) {
        const res = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
            body: JSON.stringify(body || {}),
        });
        let data = {};
        try { data = await res.json(); } catch (e) { /* not JSON */ }
        if (!res.ok) throw new Error(data.error || `Server answered ${res.status}`);
        return data;
    }

    function keyToBytes(base64) {
        const padded = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
        const raw = atob(padded);
        return Uint8Array.from(raw, (c) => c.charCodeAt(0));
    }

    async function registration() {
        return navigator.serviceWorker.register(URLS.sw, { scope: "/" });
    }

    async function currentSubscription() {
        if (!supported) return null;
        const reg = await navigator.serviceWorker.getRegistration("/");
        return reg ? reg.pushManager.getSubscription() : null;
    }

    /** One of: unconfigured, insecure, ios-install, unsupported, denied, on, off */
    async function status() {
        if (!PUBLIC_KEY) return "unconfigured";
        if (!secure) return "insecure";
        if (!supported) return isIOS && !isStandalone ? "ios-install" : "unsupported";
        if (Notification.permission === "denied") return "denied";
        const sub = await currentSubscription();
        return sub && Notification.permission === "granted" ? "on" : "off";
    }

    async function enable() {
        if (!supported) throw new Error("This browser can't receive notifications.");
        const permission = await Notification.requestPermission();
        if (permission !== "granted") throw new Error("Notifications were not allowed in the browser.");
        const reg = await registration();
        await navigator.serviceWorker.ready;
        let sub = await reg.pushManager.getSubscription();
        if (!sub) {
            sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyToBytes(PUBLIC_KEY) });
        }
        return post(URLS.subscribe, sub.toJSON());
    }

    async function disable() {
        const sub = await currentSubscription();
        if (!sub) return { ok: true };
        await post(URLS.unsubscribe, { endpoint: sub.endpoint });
        await sub.unsubscribe();
        return { ok: true };
    }

    function test() {
        return post(URLS.test, {});
    }

    // ---------- UI helpers ----------

    const TEXT = {
        on: ["fa-bell", "ok", "Reminders are ON for this device."],
        off: ["fa-bell-slash", "muted", "Reminders are off for this device."],
        denied: ["fa-ban", "off", "Notifications are blocked for this site. Allow them in your browser's site settings (the lock icon next to the address), then reload."],
        unsupported: ["fa-exclamation-triangle", "off", "This browser can't receive notifications. Try Chrome, Edge or Firefox."],
        "ios-install": ["fa-mobile-alt", "muted", "On iPhone/iPad: tap Share → \"Add to Home Screen\", open TaskMaster from the home screen, then turn reminders on there (iOS 16.4+)."],
        insecure: ["fa-lock", "off", "Notifications need a secure (https://) connection. They work on this computer at localhost, and on phones once the site is online with https."],
        unconfigured: ["fa-tools", "off", "Notifications are not set up on this server yet (an admin needs to run: python manage.py generate_vapid_keys)."],
    };

    async function renderWidget(el) {
        const state = await status();
        const [icon, tone, message] = TEXT[state];
        const compact = el.hasAttribute("data-compact");
        let buttons = "";
        if (state === "off") buttons = '<button type="button" class="btn btn-primary" data-push-action="enable"><i class="fas fa-bell"></i> Turn on for this device</button>';
        if (state === "on") buttons = testButtonHtml(compact)
            + (compact ? "" : '<button type="button" class="push-off-link" data-push-action="disable"><i class="fas fa-bell-slash"></i> Turn off on this device</button>');
        el.innerHTML = `
            <div class="push-status push-${tone}"><i class="fas ${icon}"></i><span>${message}</span></div>
            ${buttons ? `<div class="push-buttons">${buttons}</div>` : ""}
            <div class="push-feedback" role="status" aria-live="polite"></div>`;
        el.dataset.state = state;
    }

    function testButtonHtml(compact) {
        return `<button type="button" class="push-test-btn${compact ? " push-test-btn--compact" : ""}" data-push-action="test">
                <span class="pt-icon"><i class="fas fa-paper-plane"></i></span>
                <span class="pt-text"><strong>Send a test notification</strong><small>Check it pops up on your devices</small></span>
                <span class="pt-arrow"><i class="fas fa-chevron-right"></i></span>
            </button>`;
    }

    // Sending → delivered / failed, shown on the button itself.
    function setTestState(button, state, title, detail) {
        const icons = { sending: "fa-circle-notch fa-spin", ok: "fa-check", error: "fa-exclamation", idle: button.dataset.icon };
        if (!button.dataset.icon) {
            button.dataset.icon = button.querySelector(".pt-icon i").className.replace("fas ", "");
            button.dataset.title = button.querySelector(".pt-text strong").textContent;
            button.dataset.detail = button.querySelector(".pt-text small").textContent;
        }
        button.classList.remove("is-sending", "is-ok", "is-error");
        if (state !== "idle") button.classList.add("is-" + state);
        button.disabled = state === "sending";
        button.setAttribute("aria-busy", state === "sending" ? "true" : "false");
        button.querySelector(".pt-icon i").className = "fas " + (icons[state] || button.dataset.icon);
        button.querySelector(".pt-text strong").textContent = title || button.dataset.title;
        button.querySelector(".pt-text small").textContent = detail || button.dataset.detail;
        clearTimeout(button._reset);
        if (state === "ok" || state === "error") {
            button._reset = setTimeout(() => setTestState(button, "idle"), 6000);
        }
    }

    async function runTest(button, request, okText) {
        setTestState(button, "sending", "Sending…", "This takes a second");
        try {
            const res = await request();
            if (res.delivered === 0) {
                setTestState(button, "error", "Nothing arrived", "No device accepted it. Turn notifications off and on again.");
            } else {
                setTestState(button, "ok", "Sent!", okText(res));
            }
        } catch (err) {
            setTestState(button, "error", "Couldn't send", err.message);
        }
    }

    // "Send a test email" (backup channel) on the profile page.
    document.addEventListener("click", (event) => {
        const button = event.target.closest("[data-email-test]");
        if (!button || button.disabled) return;
        runTest(button, () => post(button.dataset.emailTest, {}), (res) => `Check the inbox of ${res.to} (and spam).`);
    });

    async function handleAction(el, action, button) {
        if (action === "test") {
            // The test button shows its own progress and stays in place (no re-render).
            await runTest(button, test, (res) => `Delivered to ${res.delivered} device${res.delivered === 1 ? "" : "s"}. It should pop up now.`);
            return;
        }
        const feedback = el.querySelector(".push-feedback");
        button.disabled = true;
        try {
            if (action === "enable") {
                const res = await enable();
                feedback.textContent = `Done! ${res.device || "This device"} will now get your reminders.`;
                if (el.hasAttribute("data-reload-on-change")) setTimeout(() => location.reload(), 1200);
            } else if (action === "disable") {
                await disable();
                feedback.textContent = "This device will no longer get reminders.";
                if (el.hasAttribute("data-reload-on-change")) setTimeout(() => location.reload(), 1200);
            } else if (action === "test") {
                const res = await test();
                feedback.textContent = res.delivered
                    ? `Test sent to ${res.delivered} device${res.delivered === 1 ? "" : "s"}. It should pop up in a few seconds.`
                    : "No device accepted the test. Try turning notifications off and on again.";
            }
        } catch (err) {
            feedback.textContent = err.message;
        } finally {
            button.disabled = false;
            const keep = feedback.textContent;
            await renderWidget(el);
            el.querySelector(".push-feedback").textContent = keep;
        }
    }

    function init() {
        document.querySelectorAll("[data-push-widget]").forEach((el) => {
            renderWidget(el);
            el.addEventListener("click", (event) => {
                const button = event.target.closest("[data-push-action]");
                if (button) handleAction(el, button.dataset.pushAction, button);
            });
        });

        // Gentle prompt on the dashboard, only when this device can be set up and the user hasn't dismissed it.
        const prompt = document.querySelector("[data-push-prompt]");
        if (prompt) {
            let dismissed = false;
            try { dismissed = localStorage.getItem("tm-push-prompt-dismissed") === "1"; } catch (e) { /* ignore */ }
            status().then((state) => {
                if (state === "off" && !dismissed) prompt.hidden = false;
            });
            prompt.addEventListener("click", async (event) => {
                if (event.target.closest("[data-push-dismiss]")) {
                    prompt.hidden = true;
                    try { localStorage.setItem("tm-push-prompt-dismissed", "1"); } catch (e) { /* ignore */ }
                }
                if (event.target.closest("[data-push-enable]")) {
                    const text = prompt.querySelector("[data-push-text]");
                    try {
                        const res = await enable();
                        text.textContent = `🔔 Reminders are on for ${res.device || "this device"}!`;
                        setTimeout(() => { prompt.hidden = true; }, 2500);
                    } catch (err) {
                        text.textContent = err.message;
                    }
                }
            });
        }

        // Keep the service worker registered on devices that already opted in.
        if (supported && secure && PUBLIC_KEY && Notification.permission === "granted") {
            registration().catch(() => {});
        }
    }

    window.TaskMasterPush = { supported, status, enable, disable, test };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
})();
