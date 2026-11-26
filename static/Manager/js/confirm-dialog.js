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
  background:rgba(5,7,15,.62);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);opacity:0;transition:opacity .18s ease}
.tmc-backdrop.show{opacity:1}
.tmc-box{width:100%;max-width:420px;background:linear-gradient(180deg,#1a1f35,#141829);color:#e8ecff;border:1px solid rgba(255,255,255,.09);
  border-radius:20px;padding:26px 24px 20px;box-shadow:0 24px 70px rgba(0,0,0,.55);text-align:center;font-family:Inter,system-ui,sans-serif;
  transform:translateY(10px) scale(.97);transition:transform .2s cubic-bezier(.2,.9,.3,1.2)}
.tmc-backdrop.show .tmc-box{transform:none}
.tmc-icon{width:58px;height:58px;margin:0 auto 14px;border-radius:50%;display:grid;place-items:center;font-size:22px;
  color:#f87171;background:rgba(248,113,113,.12);border:1px solid rgba(248,113,113,.35)}
.tmc-box.warning .tmc-icon{color:#fbbf24;background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.35)}
.tmc-box.info .tmc-icon{color:#a78bfa;background:rgba(124,109,240,.14);border-color:rgba(124,109,240,.4)}
.tmc-title{font-size:1.15rem;font-weight:700;margin:0 0 6px}
.tmc-msg{color:#a9b4d6;font-size:.9rem;line-height:1.55;margin:0 0 14px}
.tmc-item{text-align:left;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);border-left:3px solid #f87171;
  border-radius:10px;padding:10px 12px;margin:0 0 16px;font-weight:600;font-size:.92rem;word-break:break-word}
.tmc-box.warning .tmc-item{border-left-color:#fbbf24}.tmc-box.info .tmc-item{border-left-color:#a78bfa}
.tmc-actions{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:4px}
.tmc-btn{flex:1 1 130px;padding:11px 18px;border-radius:999px;font:600 .9rem Inter,system-ui,sans-serif;cursor:pointer;
  border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.05);color:#e8ecff;transition:background .15s,border-color .15s,transform .15s}
.tmc-btn:hover{background:rgba(255,255,255,.09);border-color:rgba(167,139,250,.6)}
.tmc-btn:focus-visible{outline:none;box-shadow:0 0 0 3px rgba(124,109,240,.45)}
.tmc-btn.ok{background:linear-gradient(135deg,#ef4444,#dc2626);border-color:transparent;color:#fff}
.tmc-btn.ok:hover{transform:translateY(-1px);box-shadow:0 8px 24px rgba(239,68,68,.35)}
.tmc-box.warning .tmc-btn.ok{background:linear-gradient(135deg,#f59e0b,#d97706)}
.tmc-box.info .tmc-btn.ok{background:linear-gradient(135deg,#7c6df0,#5eead4);color:#0b0e1a}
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
