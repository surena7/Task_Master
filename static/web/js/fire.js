/* The streak's flame, drawn live as twisting ribbons of light.
 * Any <canvas data-fire> gets one. data-fire="low" is a quieter copy; data-x sets where it stands (0 to 1).
 * Colours come from the --fire-1..6 tokens. Each ribbon fades out before its tip, so the top dissolves
 * instead of ending in loose threads. It sleeps off screen and in hidden tabs, draws one still frame for
 * people who prefer less motion, and the page reads fine without it. */
(function () {
    var canvases = document.querySelectorAll("canvas[data-fire]");
    if (!canvases.length || !window.requestAnimationFrame) return;
    var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var css = getComputedStyle(document.documentElement);
    var palette = ["--fire-1", "--fire-2", "--fire-3", "--fire-4", "--fire-5", "--fire-6"].map(function (n) {
        return css.getPropertyValue(n).trim() || "#ff5a1f";
    });

    function Fire(canvas) {
        var ctx = canvas.getContext("2d");
        if (!ctx) return;
        var low = canvas.dataset.fire === "low";
        var RIBBONS = low ? 5 : 8, LINES = low ? 16 : 24, STEPS = 64;
        var w = 0, h = 0, t = Math.random() * 50, surge = 0, lean = 0, leanTo = 0;
        var running = false, visible = false, raf = 0, last = 0;
        var ribbons = [];
        for (var r = 0; r < RIBBONS; r++) {
            ribbons.push({
                phase: r * 1.7 + Math.random(),
                speed: 0.5 + Math.random() * 0.35,
                width: 0.6 + Math.random() * 0.5,
                height: 0.78 + Math.random() * 0.2,
                offset: (r - (RIBBONS - 1) / 2) * 0.04,
                c1: palette[r % palette.length],
                c2: palette[(r + 2) % palette.length],
                c3: palette[(r + 4) % palette.length]
            });
        }

        function size() {
            var rect = canvas.getBoundingClientRect();
            var dpr = Math.min(window.devicePixelRatio || 1, 2);
            w = rect.width; h = rect.height;
            canvas.width = Math.max(1, Math.round(w * dpr));
            canvas.height = Math.max(1, Math.round(h * dpr));
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            if (!running) draw();
        }

        function draw() {
            ctx.clearRect(0, 0, w, h);
            if (!w || !h) return;
            ctx.globalCompositeOperation = "lighter";
            var cx = w * (parseFloat(canvas.dataset.x) || 0.5);
            var base = h * 1.02;
            var H = Math.min(h * (low ? 0.85 : 1.0), w * 1.3) * (1 + surge * 0.12);
            var W = Math.min(w * 0.5, H * (low ? 0.34 : 0.44)) * (1 + surge * 0.3);
            for (var i = 0; i < ribbons.length; i++) {
                var rb = ribbons[i];
                var top = base - H * rb.height;
                var grad = ctx.createLinearGradient(0, base, 0, top);
                grad.addColorStop(0, rb.c1);
                grad.addColorStop(0.4, rb.c2);
                grad.addColorStop(0.75, rb.c3);
                grad.addColorStop(1, "rgba(0,0,0,0)");
                ctx.strokeStyle = grad;
                ctx.lineWidth = 1.2;
                for (var k = 0; k < LINES; k++) {
                    var kk = k / (LINES - 1);
                    var twist = Math.sin(kk * Math.PI * 2 + t * rb.speed * 1.3 + rb.phase);
                    ctx.globalAlpha = (0.06 + 0.3 * Math.abs(twist)) * (low ? 0.75 : 1) * (1 + surge * 0.6);
                    ctx.beginPath();
                    for (var s = 0; s <= STEPS; s++) {
                        var p = s / STEPS;                    // the gradient fades the last stretch out
                        var env = Math.pow(Math.sin(Math.PI * Math.min(1, p * 1.12 + 0.03)), 0.85) * (1 - p * 0.5);
                        var wave = Math.sin(p * 5.2 - t * rb.speed * 2 + rb.phase) * 0.6
                                 + Math.sin(p * 9.1 - t * rb.speed * 3.1 + rb.phase * 1.3) * 0.25;
                        var band = (kk - 0.5) * 0.45 * Math.cos(p * 4 + t * rb.speed + rb.phase);
                        var x = cx + rb.offset * w * 0.3 + (wave * rb.width + band) * W * env + lean * p * p * W * 0.7;
                        var y = base - p * H * rb.height;
                        if (s) ctx.lineTo(x, y); else ctx.moveTo(x, y);
                    }
                    ctx.stroke();
                }
            }
            ctx.globalAlpha = 1;
            ctx.globalCompositeOperation = "source-over";
        }

        function frame(now) {
            var dt = Math.min(0.05, (now - (last || now)) / 1000);
            last = now;
            t += dt * (1 + surge * 1.6);
            surge *= Math.pow(0.3, dt);
            lean += (leanTo - lean) * Math.min(1, dt * 3);
            draw();
            raf = requestAnimationFrame(frame);
        }
        function start() { if (running || calm) return; running = true; last = 0; raf = requestAnimationFrame(frame); }
        function stop() { running = false; cancelAnimationFrame(raf); }

        if ("ResizeObserver" in window) new ResizeObserver(size).observe(canvas); else window.addEventListener("resize", size);
        if ("IntersectionObserver" in window) {
            new IntersectionObserver(function (e) {
                visible = e[0].isIntersecting;
                if (visible && !document.hidden) start(); else stop();
            }).observe(canvas);
        } else { visible = true; start(); }
        document.addEventListener("visibilitychange", function () {
            if (document.hidden) stop(); else if (visible) start();
        });
        if (!low) {
            window.addEventListener("pointermove", function (e) {
                leanTo = (e.clientX / window.innerWidth - 0.5) * 0.8;
            }, { passive: true });
            document.addEventListener("fire:surge", function () { surge = 1; if (calm) draw(); });
        }
        size();
    }

    Array.prototype.forEach.call(canvases, Fire);
})();
