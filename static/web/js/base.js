/* Home page: navbar edge on scroll, the example task list you can tick,
 * embers drifting up behind the top section, and sections that ease in. */
(function () {
    "use strict";
    var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // Navbar gets a bottom edge once you scroll
    var navbar = document.getElementById("navbar");
    if (navbar) {
        var onScroll = function () { navbar.classList.toggle("scrolled", window.scrollY > 24); };
        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();
    }

    // The example list: tick tasks on and off
    document.querySelectorAll(".task-item .check").forEach(function (check) {
        check.addEventListener("click", function () {
            var item = check.closest(".task-item");
            var text = item.querySelector(".task-text");
            var tag = item.querySelector(".task-tag");
            var done = !check.classList.contains("done");
            check.classList.toggle("done", done);
            text.classList.toggle("done", done);
            if (tag) {
                if (done) { tag.dataset.was = tag.textContent; tag.dataset.cls = tag.className; tag.textContent = "Done"; tag.className = "task-tag done-tag"; }
                else { tag.textContent = tag.dataset.was || "To do"; tag.className = tag.dataset.cls || "task-tag"; }
            }
            if (done && !calm) {
                check.classList.remove("burst"); void check.offsetWidth; check.classList.add("burst");
                var pts = document.createElement("span");
                pts.className = "preview-points";
                pts.textContent = "+5";
                item.appendChild(pts);
                setTimeout(function () { pts.remove(); }, 900);
            }
        });
    });

    // Space / Enter tick them too
    document.querySelectorAll(".task-item .check").forEach(function (check) {
        check.addEventListener("keydown", function (e) {
            if (e.key === " " || e.key === "Enter") { e.preventDefault(); check.click(); }
        });
    });

    // Smooth scrolling for links within the page
    document.querySelectorAll('a[href^="#"]').forEach(function (a) {
        a.addEventListener("click", function (e) {
            var target = a.getAttribute("href").length > 1 && document.querySelector(a.getAttribute("href"));
            if (!target) return;
            e.preventDefault();
            target.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
        });
    });

    // Sections ease in as they come into view
    var reveals = document.querySelectorAll(".reveal");
    if (calm || !("IntersectionObserver" in window)) {
        reveals.forEach(function (el) { el.classList.add("in"); });
    } else {
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (en) {
                if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
            });
        }, { rootMargin: "0px 0px -10% 0px", threshold: .08 });
        reveals.forEach(function (el) { io.observe(el); });
    }

    // Embers drifting up behind the top of the page
    var canvas = document.getElementById("embers");
    if (!canvas || calm || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = 0, h = 0, sparks = [];

    function resize() {
        var r = canvas.getBoundingClientRect();
        w = r.width; h = r.height;
        canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        var want = Math.round(Math.min(70, w / 18));
        while (sparks.length < want) sparks.push(spawn(true));
        sparks.length = want;
    }
    function spawn(anywhere) {
        return {
            x: Math.random() * w,
            y: anywhere ? Math.random() * h : h + 10,
            r: .6 + Math.random() * 1.8,
            vy: .25 + Math.random() * .7,
            sway: Math.random() * Math.PI * 2,
            swaySpeed: .004 + Math.random() * .01,
            life: .35 + Math.random() * .65,
            hue: 18 + Math.random() * 22
        };
    }
    var running = true;
    document.addEventListener("visibilitychange", function () {
        running = !document.hidden;
        if (running) requestAnimationFrame(frame);
    });
    function frame() {
        if (!running) return;
        ctx.clearRect(0, 0, w, h);
        ctx.globalCompositeOperation = "lighter";
        for (var i = 0; i < sparks.length; i++) {
            var s = sparks[i];
            s.y -= s.vy;
            s.sway += s.swaySpeed;
            s.x += Math.sin(s.sway) * .35;
            var fade = Math.max(0, Math.min(1, s.y / h)) * s.life;
            if (s.y < -10 || fade <= 0.01) { sparks[i] = spawn(false); continue; }
            var g = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r * 4);
            g.addColorStop(0, "hsla(" + s.hue + ", 100%, 70%, " + fade + ")");
            g.addColorStop(.4, "hsla(" + s.hue + ", 100%, 55%, " + fade * .45 + ")");
            g.addColorStop(1, "hsla(" + s.hue + ", 100%, 50%, 0)");
            ctx.fillStyle = g;
            ctx.beginPath(); ctx.arc(s.x, s.y, s.r * 4, 0, Math.PI * 2); ctx.fill();
        }
        requestAnimationFrame(frame);
    }
    window.addEventListener("resize", resize);
    resize();
    requestAnimationFrame(frame);
})();
