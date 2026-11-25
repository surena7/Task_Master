/* TaskMaster overlay coordinator: only one full-screen layer at a time.
 *
 * The guided tour, the "achievement unlocked" popup and the dashboard's form
 * modals all cover the page. If two of them opened together they would fight
 * over clicks and the Escape key. Each one asks for a turn here instead:
 *
 *   TMOverlay.request("achievements", TMOverlay.PRIORITY.achievements, openFn)
 *   TMOverlay.release("achievements")      // when it closes
 *   TMOverlay.hold("task-form")            // something already on screen
 *
 * Nothing opens until the page has finished parsing, so every layer has asked
 * by then and the most important one goes first, whatever order the scripts ran in.
 * Load this file in <head>, before the other scripts.
 */
(function () {
    "use strict";
    if (window.TMOverlay) return;

    const PRIORITY = { modal: 100, tour: 50, achievements: 20 };
    const GAP_MS = 450;            // pause between one layer closing and the next opening
    const queue = [];
    let active = null;
    let ready = document.readyState !== "loading";
    let timer = null;

    function pump(delay) {
        clearTimeout(timer);
        timer = setTimeout(function () {
            if (!ready || active || !queue.length) return;
            queue.sort(function (a, b) { return b.priority - a.priority || a.order - b.order; });
            const item = queue.shift();
            active = item.name;
            try {
                item.open();
            } catch (err) {
                // A broken layer must never block the others.
                console.error("Overlay '" + item.name + "' failed to open:", err);
                active = null;
                pump(0);
            }
        }, delay || 0);
    }

    let order = 0;
    const TMOverlay = {
        PRIORITY: PRIORITY,

        /** Ask to open a layer. `open` is called when it's this layer's turn. */
        request: function (name, priority, open) {
            if (active === name || queue.some(function (q) { return q.name === name; })) return;
            queue.push({ name: name, priority: priority, open: open, order: order++ });
            pump(0);
        },

        /** The layer closed (or decided not to open): let the next one in. */
        release: function (name) {
            const i = queue.findIndex(function (q) { return q.name === name; });
            if (i >= 0) queue.splice(i, 1);
            if (active === name) {
                active = null;
                pump(GAP_MS);
            }
        },

        /** Something is already showing (e.g. a form opened by the server): block others until release. */
        hold: function (name) {
            if (!active) { active = name; return; }
            queue.push({ name: name, priority: PRIORITY.modal, open: function () {}, order: order++ });
        },

        active: function () { return active; },
        isBusy: function () { return active !== null; },
    };

    if (!ready) {
        document.addEventListener("DOMContentLoaded", function () { ready = true; pump(0); });
    }
    window.TMOverlay = TMOverlay;
})();
