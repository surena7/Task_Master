/* Live display for running task stopwatches.
 * Any element with a non-empty data-started (ISO time) counts up every second.
 * data-spent = minutes already saved, data-estimate = estimated minutes (optional).
 * The time itself is saved on the server when the stopwatch is stopped. */
(function () {
    function fmtMinutes(m) {
        m = Math.max(0, Math.floor(m));
        var h = Math.floor(m / 60), r = m % 60;
        if (h && r) return h + " h " + r + " min";
        return h ? h + " h" : r + " min";
    }
    function fmtClock(sec) {
        sec = Math.max(0, Math.floor(sec));
        var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
        var mm = (m < 10 ? "0" : "") + m, ss = (s < 10 ? "0" : "") + s;
        return h ? h + ":" + mm + ":" + ss : m + ":" + ss;
    }
    function tick() {
        document.querySelectorAll("[data-started]").forEach(function (el) {
            var started = el.getAttribute("data-started");
            if (!started) return;
            var t = Date.parse(started);
            if (isNaN(t)) return;
            var sec = (Date.now() - t) / 1000;
            var spent = parseInt(el.getAttribute("data-spent") || "0", 10) + sec / 60;
            var est = parseInt(el.getAttribute("data-estimate") || "0", 10);
            var text = el.querySelector(".timer-text");
            if (text) {
                text.textContent = "▶ " + fmtClock(sec) + " · " + fmtMinutes(spent) + (est ? " / " + fmtMinutes(est) : "");
            }
            var live = el.querySelector("[data-timer-live]");
            if (live) live.textContent = fmtClock(sec);
        });
    }
    tick();
    setInterval(tick, 1000);
})();
