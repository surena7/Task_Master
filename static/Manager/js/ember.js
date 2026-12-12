/* Small touches of life for the app pages:
 *  - big numbers count up when the page opens,
 *  - ticking a task off gives a little burst before the page reloads.
 * Everything is skipped for people who ask their device for less motion. */
(function () {
    "use strict";
    var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function countUp(el) {
        if (el.children.length) return;
        var text = el.textContent.trim();
        if (!/^\d{1,6}$/.test(text)) return;
        var target = parseInt(text, 10);
        if (target < 2) return;
        var start = null, duration = Math.min(1200, 500 + target * 3);
        el.textContent = "0";
        function step(now) {
            if (start === null) start = now;
            var p = Math.min(1, (now - start) / duration);
            el.textContent = String(Math.round(target * (1 - Math.pow(1 - p, 3))));
            if (p < 1) requestAnimationFrame(step); else el.textContent = text;
        }
        setTimeout(function () { requestAnimationFrame(step); }, 180);
    }

    // Tick a task: burst, the row eases off, then the form is sent as usual.
    document.addEventListener("submit", function (e) {
        var form = e.target;
        if (calm || !form.matches || !form.matches(".check-form") || form.dataset.going) return;
        var btn = form.querySelector("button.check");
        if (!btn || btn.classList.contains("done")) return;
        e.preventDefault();
        form.dataset.going = "1";
        btn.classList.add("burst");
        var row = form.closest(".task-row, .task-list > li");
        if (row) row.classList.add("leaving");
        var r = btn.getBoundingClientRect();
        var tag = document.createElement("div");
        tag.className = "floating-points";
        tag.textContent = "Done";
        tag.style.left = (r.left + r.width / 2) + "px";
        tag.style.top = (r.top - 6) + "px";
        document.body.appendChild(tag);
        setTimeout(function () { form.submit(); }, 430);
    });

    document.addEventListener("DOMContentLoaded", function () {
        if (calm) return;
        document.querySelectorAll(".stat .value, .podium-card .score strong, .streak-card .big").forEach(function (el) {
            // Only the number itself, not the label next to it
            var first = el.firstChild;
            if (el.children.length && first && first.nodeType === 3 && /^\s*\d+\s*$/.test(first.nodeValue)) {
                var raw = first.nodeValue, num = raw.trim();
                if (parseInt(num, 10) < 2) return;
                var span = document.createElement("span");
                span.textContent = num;
                el.replaceChild(span, first);
                el.insertBefore(document.createTextNode(raw.slice(raw.indexOf(num) + num.length)), span.nextSibling);
                countUp(span);
            } else {
                countUp(el);
            }
        });
    });
})();
