/* TaskMaster confirm dialog: a styled "Are you sure?" box instead of the browser's plain confirm().
 *
 * Put the question on a form (or on one submit button of a form):
 *
 *   <form method="post" action="..." data-confirm="Delete this task?"
 *         data-confirm-title="Delete task"          (optional heading)
 *         data-confirm-item="Pay the rent"          (optional: the thing being deleted, shown in a box)
 *         data-confirm-ok="Delete"                  (optional: text of the confirm button)
 *         data-confirm-tone="danger|warning|info">  (optional: colors, default danger)
 *
 * When confirmed the form is sent exactly as before (including which button was clicked).
 * Without JavaScript the forms still work, they just don't ask first.
 */
(function () {
    "use strict";
    if (window.TMConfirm) return;

    const ICONS = { danger: "fa-trash-alt", warning: "fa-exclamation-triangle", info: "fa-question" };
    const CSS = `
.tmc-backdrop{position:fixed;inset:0;z-index:10000;display:flex;align-items:center;justify-content:center;padding:16px;
  background:rgba(15,17,20,.45);opacity:0;transition:opacity .15s ease}
.tmc-backdrop.show{opacity:1}
.tmc-box{width:100%;max-width:420px;max-height:calc(100vh - 32px);overflow-y:auto;background:var(--surface,#fff);color:var(--text,#15181e);
  border:1px solid var(--border,#e3e6eb);border-radius:var(--radius-lg,12px);padding:20px 20px 16px;box-shadow:var(--shadow-lg,0 12px 32px rgba(16,24,40,.16));
  text-align:left;font-family:var(--font,system-ui,sans-serif);font-size:14px;transform:translateY(6px);transition:transform .15s ease}
.tmc-backdrop.show .tmc-box{transform:none}
.tmc-icon{width:36px;height:36px;margin:0 0 12px;border-radius:50%;display:grid;place-items:center;font-size:14px;
  color:var(--danger,#d4342a);background:var(--danger-soft,#fdeceb)}
.tmc-box.warning .tmc-icon{color:var(--warning,#b25e09);background:var(--warning-soft,#fdf3e5)}
.tmc-box.info .tmc-icon{color:var(--accent-text,#2f47cc);background:var(--accent-soft,#eef1ff)}
.tmc-title{font-size:16px;font-weight:600;margin:0 0 6px}
.tmc-msg{color:var(--text-2,#4a5160);font-size:13.5px;line-height:1.55;margin:0 0 14px}
.tmc-item{background:var(--surface-2,#f3f4f7);border-radius:var(--radius,8px);padding:9px 12px;margin:0 0 16px;font-weight:500;font-size:13.5px;word-break:break-word}
.tmc-actions{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;margin-top:4px}
.tmc-btn{height:34px;padding:0 14px;border-radius:var(--radius,8px);font:500 13.5px var(--font,system-ui,sans-serif);cursor:pointer;
  border:1px solid var(--border-strong,#cfd4dc);background:var(--surface,#fff);color:var(--text,#15181e);transition:background-color .12s}
.tmc-btn:hover{background:var(--surface-2,#f3f4f7)}
.tmc-btn:focus-visible{outline:none;box-shadow:var(--ring,0 0 0 3px rgba(61,90,254,.22))}
.tmc-btn.ok{background:var(--danger,#d4342a);border-color:var(--danger,#d4342a);color:#fff}
.tmc-btn.ok:hover{filter:brightness(.94)}
.tmc-box.warning .tmc-btn.ok{background:var(--warning,#b25e09);border-color:var(--warning,#b25e09)}
.tmc-box.info .tmc-btn.ok{background:var(--accent,#3d5afe);border-color:var(--accent,#3d5afe);color:var(--on-accent,#fff)}
@media (prefers-reduced-motion:reduce){.tmc-backdrop,.tmc-box{transition:none}}`;

    let styleAdded = false;
    function addStyle() {
        if (styleAdded) return;
        const s = document.createElement("style");
        s.textContent = CSS;
        document.head.appendChild(s);
        styleAdded = true;
    }

    function el(tag, cls, text) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text) e.textContent = text;
        return e;
    }

    /** Show the dialog. Resolves true (confirmed) or false (cancelled). */
    function ask(opts) {
        addStyle();
        const tone = ICONS[opts.tone] ? opts.tone : "danger";
        return new Promise(function (resolve) {
            const lastFocus = document.activeElement;
            const backdrop = el("div", "tmc-backdrop");
            const box = el("div", "tmc-box " + tone);
            box.setAttribute("role", "alertdialog");
            box.setAttribute("aria-modal", "true");
            const titleId = "tmc-title-" + Date.now();
            box.setAttribute("aria-labelledby", titleId);

            const icon = el("div", "tmc-icon");
            icon.innerHTML = '<i class="fas ' + ICONS[tone] + '" aria-hidden="true"></i>';
            const title = el("h2", "tmc-title", opts.title || "Are you sure?");
            title.id = titleId;
            box.appendChild(icon);
            box.appendChild(title);
            if (opts.message) box.appendChild(el("p", "tmc-msg", opts.message));
            if (opts.item) box.appendChild(el("div", "tmc-item", opts.item));

            const actions = el("div", "tmc-actions");
            const cancel = el("button", "tmc-btn", opts.cancel || "Cancel");
            const ok = el("button", "tmc-btn ok", opts.ok || "Delete");
            cancel.type = ok.type = "button";
            actions.appendChild(cancel);
            actions.appendChild(ok);
            box.appendChild(actions);
            backdrop.appendChild(box);
            document.body.appendChild(backdrop);

            const usesOverlay = window.TMOverlay && !TMOverlay.isBusy();
            if (usesOverlay) TMOverlay.hold("confirm");   // keep other pop-ups away while asking

            function close(answer) {
                document.removeEventListener("keydown", onKey, true);
                backdrop.classList.remove("show");
                setTimeout(function () { backdrop.remove(); }, 180);
                if (usesOverlay) TMOverlay.release("confirm");
                if (lastFocus && lastFocus.focus) lastFocus.focus();
                resolve(answer);
            }
            function onKey(e) {
                if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(false); }
                if (e.key === "Tab") {   // keep focus inside the dialog
                    e.preventDefault();
                    (document.activeElement === cancel ? ok : cancel).focus();
                }
            }
            cancel.addEventListener("click", function () { close(false); });
            ok.addEventListener("click", function () { close(true); });
            backdrop.addEventListener("mousedown", function (e) { if (e.target === backdrop) close(false); });
            document.addEventListener("keydown", onKey, true);
            requestAnimationFrame(function () { backdrop.classList.add("show"); cancel.focus(); });
        });
    }

    function optionsFrom(node) {
        const d = node.dataset;
        return { message: d.confirm, title: d.confirmTitle, item: d.confirmItem, ok: d.confirmOk, tone: d.confirmTone };
    }

    // Clicks on a submit button that carries its own question.
    document.addEventListener("click", function (e) {
        const btn = e.target.closest("button[data-confirm], input[type=submit][data-confirm]");
        if (!btn || !btn.form || btn.dataset.tmcOk === "1") return;
        e.preventDefault();
        ask(optionsFrom(btn)).then(function (yes) {
            if (!yes) return;
            btn.dataset.tmcOk = "1";
            btn.form.dataset.tmcOk = "1";
            btn.form.requestSubmit ? btn.form.requestSubmit(btn) : btn.click();
        });
    }, true);

    // Forms that ask before sending.
    document.addEventListener("submit", function (e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-confirm")) return;
        if (form.dataset.tmcOk === "1") { delete form.dataset.tmcOk; return; }
        e.preventDefault();
        const submitter = e.submitter || null;
        ask(optionsFrom(form)).then(function (yes) {
            if (!yes) return;
            form.dataset.tmcOk = "1";
            if (form.requestSubmit) form.requestSubmit(submitter && submitter.form === form ? submitter : undefined);
            else form.submit();
        });
    }, true);

    window.TMConfirm = { ask: ask };
})();
