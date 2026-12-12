/* TaskMaster guided tour for new users.
 *
 * A spotlight zooms onto each part of the app (morphing between rounded boxes,
 * pills and circles) with a card that explains it. The tour moves across pages
 * (dashboard → goals → leaderboard → profile) and remembers where it is in
 * sessionStorage. "Skip" is always available.
 *
 * Start it again from anywhere with a link to   /dashboard/?tour=start
 */
(function () {
    "use strict";

    const configEl = document.getElementById("tm-tour-config");
    if (!configEl) return;
    const CFG = JSON.parse(configEl.textContent);
    const KEY = "tm-tour";
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // ---------- The steps ----------
    // page: where the step lives · target: what to highlight · shape: rounded | pill | circle
    // topic: steps with a topic can be revisited from the question at the end of the tour.
    const STEPS = [
        { page: "dashboard", type: "intro" },
        { page: "dashboard", target: '[data-tour="sidebar"]', shape: "pill", icon: "compass",
          topic: "Getting around",
          title: "Getting around",
          text: "The menu takes you everywhere: your tasks, goals and the leaderboard. On a phone it becomes the bar along the top of the screen." },
        { page: "dashboard", target: '[data-tour="new-task"]', shape: "pill", icon: "plus-circle",
          topic: "Creating tasks",
          title: "Create a task",
          text: "Give it a title, a due date and a priority. Priorities follow the urgent × important idea. You can also add tags, a description and a <b>reminder</b> that pops up on your phone or computer." },
        { page: "dashboard", target: '[data-tour="tasks"]', shape: "rounded", icon: "list-check",
          topic: "Completing tasks",
          title: "Your tasks",
          text: "Tick the check to complete a task and earn points (more on that next). Use the pencil to edit, the bin to delete and <i class=\"fas fa-rotate\"></i> to make a task repeat on a schedule." },
        { page: "dashboard", type: "points", icon: "coins",
          topic: "Earning points",
          title: "How you earn points" },
        { page: "dashboard", target: '[data-tour="streak"]', shape: "rounded", icon: "fire",
          topic: "Daily streak",
          title: "Your daily streak",
          text: "Complete at least one task every day to keep the flame burning. The longer your streak, the bigger the flame: it changes shape and colour from a small spark to a legendary golden blaze." },
        { page: "dashboard", target: '[data-tour="filters"]', shape: "pill", icon: "filter",
          title: "Find tasks quickly",
          text: "Filter by day, priority, tag, reminder or status. <b>Clear</b> shows everything again." },
        { page: "dashboard", target: '[data-tour="recurring"]', shape: "rounded", icon: "rotate",
          topic: "Repeating tasks",
          title: "Repeating tasks",
          text: "Tasks you made repeat are listed here with their next date. Finished copies can be deleted; the task still comes back on its day." },
        { page: "goals", target: '[data-tour="new-goal"]', shape: "pill", icon: "bullseye",
          topic: "Goals",
          title: "Long-term goals",
          text: "Goals are your bigger plans, like \"Learn Spanish\" or \"Run a marathon\". Create one here and update its progress as you go." },
        { page: "goals", target: '[data-tour="goals-list"]', shape: "rounded", icon: "flag-checkered",
          title: "Track your progress",
          text: "Each goal shows its status, priority and progress bar. Completing goals unlocks achievements too." },
        { page: "leaderboard", target: '[data-tour="podium"]', shape: "rounded", icon: "trophy",
          topic: "Leaderboard",
          title: "The leaderboard",
          text: "Points from completed tasks put you on the leaderboard. The top three stand on the podium with their streak flames." },
        { page: "leaderboard", target: '[data-tour="board"]', shape: "rounded", icon: "users",
          title: "Top 10 and you",
          text: "Click a name in the top 10 to visit that player's profile. If you're not in the top 10 yet, your own place is shown at the bottom." },
        { page: "profile", target: '[data-tour="avatar"]', shape: "circle", icon: "user",
          title: "Your profile",
          text: "Your initials in the menu (bottom-left on a computer, top-right on a phone) open this page: your stats, account settings and more." },
        { page: "profile", target: '[data-tour="achievements"]', shape: "rounded", icon: "award",
          topic: "Achievements",
          title: "Achievements",
          text: "Unlock badges by reaching milestones. There are five tiers, from <b>Bronze</b> to <b>Diamond</b>, and the tougher the achievement, the fancier the badge. Use <b>Show all</b> to see every one." },
        { page: "profile", target: '[data-tour="notifications"]', shape: "rounded", icon: "bell",
          topic: "Reminders",
          title: "Reminders on your devices",
          text: "Turn on notifications here on each phone or computer you use. Task reminders then arrive even when TaskMaster is closed." },
        { page: "profile", type: "outro" },
    ];

    // ---------- State ----------
    // review = true while revisiting one topic from the question at the end.
    let reviewing = false;
    function load() { try { return JSON.parse(sessionStorage.getItem(KEY)) || null; } catch (e) { return null; } }
    function save(step) { try { sessionStorage.setItem(KEY, JSON.stringify({ step: step, review: reviewing })); } catch (e) { /* ignore */ } }
    function clear() { try { sessionStorage.removeItem(KEY); } catch (e) { /* ignore */ } }

    function csrf() {
        const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : "";
    }
    function report(skipped) {
        const body = new URLSearchParams({ skipped: skipped ? "1" : "0" });
        // keepalive: the request still completes if we navigate away right after.
        fetch(CFG.doneUrl, { method: "POST", credentials: "same-origin", keepalive: true, headers: { "X-CSRFToken": csrf() }, body: body })
            .catch(function () {});
    }

    const params = new URLSearchParams(location.search);
    const page = CFG.page;
    const total = STEPS.length;

    // ---------- DOM ----------
    let root, spot, card, current = -1, target = null;

    function build() {
        root = document.createElement("div");
        root.className = "tm-tour";
        root.innerHTML =
            '<div class="tm-tour-block"></div>' +
            '<div class="tm-spot" aria-hidden="true"></div>' +
            '<div class="tm-card" role="dialog" aria-modal="true" aria-labelledby="tmTourTitle" tabindex="-1"></div>';
        document.body.appendChild(root);
        spot = root.querySelector(".tm-spot");
        card = root.querySelector(".tm-card");
        root.addEventListener("click", onClick);
        document.addEventListener("keydown", onKey);
        window.addEventListener("resize", reposition);
        window.addEventListener("scroll", reposition, true);
        const shown = root;   // the tour may already be closed by the next frame (e.g. "Skip" pressed at once)
        requestAnimationFrame(function () { if (root === shown) shown.classList.add("show"); });
    }

    function destroy() {
        if (!root) return;
        root.classList.remove("show");
        document.removeEventListener("keydown", onKey);
        window.removeEventListener("resize", reposition);
        window.removeEventListener("scroll", reposition, true);
        const r = root;
        root = null;
        setTimeout(function () {
            r.remove();
            // Now that the tour is gone, anything waiting (e.g. an achievement) can show.
            if (window.TMOverlay) window.TMOverlay.release("tour");
        }, reduceMotion ? 0 : 350);
    }

    function dots(index) {
        let html = '<div class="tm-dots" aria-hidden="true">';
        for (let i = 1; i < total - 1; i++) html += '<span class="' + (i < index ? "done" : i === index ? "on" : "") + '"></span>';
        return html + "</div>";
    }

    // Shapes illustration for the welcome card: each part of the app as a shape.
    const SHAPES = [
        ["circle", "list-check", "Tasks"], ["hex", "bullseye", "Goals"], ["pill", "fire", "Streak"],
        ["diamond", "trophy", "Leaderboard"], ["square", "award", "Achievements"], ["circle", "bell", "Reminders"],
    ];
    function shapesHtml() {
        return '<div class="tm-shapes">' + SHAPES.map(function (s, i) {
            return '<div class="tm-shape tm-shape-' + s[0] + '" style="--i:' + i + '"><span><i class="fas fa-' + s[1] + '"></i></span><small>' + s[2] + "</small></div>";
        }).join("") + "</div>";
    }

    function header(step, index) {
        const count = reviewing ? "Review · " + step.topic : "Step " + index + " of " + (total - 2);
        return '<div class="tm-head"><span class="tm-icon"><i class="fas fa-' + step.icon + '"></i></span>' +
            '<span class="tm-count">' + count + "</span>" +
            '<button type="button" class="tm-skip" data-tour-act="skip">' + (reviewing ? "End tour" : "Skip tour") + "</button></div>";
    }

    function nav(index) {
        if (reviewing) {
            return '<div class="tm-actions"><button type="button" class="tm-btn tm-primary" data-tour-act="to-question">' +
                '<i class="fas fa-check"></i> Got it, back to the questions</button></div>';
        }
        const back = index > 0 ? '<button type="button" class="tm-btn tm-ghost" data-tour-act="back"><i class="fas fa-arrow-left"></i> Back</button>' : "";
        const next = STEPS[index + 1];
        const leaving = next && next.page !== page;
        const label = next && next.type === "outro" ? 'Finish <i class="fas fa-flag-checkered"></i>'
            : leaving ? "Next: " + pageName(next.page) + ' <i class="fas fa-arrow-right"></i>'
            : 'Next <i class="fas fa-arrow-right"></i>';
        return '<div class="tm-actions">' + back + '<button type="button" class="tm-btn tm-primary" data-tour-act="next">' + label + "</button></div>";
    }

    // The point rules (they match CustomUser.task_score / daily_login_reward on the server).
    function pointsHtml() {
        const rows = [
            ["check-circle", "+5", "for every task you complete", "Your first 10 tasks each day earn points (up to 50)."],
            ["bolt", "+10", "daily bonus", "When you complete your 3rd task of the day."],
            ["door-open", "+5", "daily visit", "The first time you open your dashboard each day."],
        ];
        return '<div class="tm-points">' + rows.map(function (r, i) {
            return '<div class="tm-point" style="--i:' + i + '"><span class="tm-point-icon"><i class="fas fa-' + r[0] + '"></i></span>' +
                '<span class="tm-point-value">' + r[1] + "</span>" +
                '<span class="tm-point-text"><b>' + r[2] + "</b><small>" + r[3] + "</small></span></div>";
        }).join("") + "</div>" +
            '<div class="tm-example"><i class="fas fa-calculator"></i><span><b>Example day:</b> open TaskMaster (+5) and finish 3 tasks ' +
            "(+15, then +10 bonus) = <b>30 points</b>. The most you can earn in one day is <b>65</b>.</span></div>" +
            "<p>Points decide your place on the leaderboard and unlock achievements like <i>Century</i> (100 points). " +
            "After 10 tasks you can keep completing tasks; they just don't add more points that day.</p>";
    }

    function topicsHtml() {
        return '<div class="tm-topics">' + STEPS.map(function (s, i) {
            if (!s.topic) return "";
            return '<button type="button" class="tm-topic" data-tour-act="review" data-step="' + i + '"><i class="fas fa-' + s.icon + '"></i> ' + s.topic + "</button>";
        }).join("") + "</div>";
    }

    function renderCard(step, index) {
        if (step.type === "points") {
            card.className = "tm-card tm-center tm-wide tm-points-card";
            card.innerHTML = header(step, index) + '<h3 id="tmTourTitle">' + step.title + "</h3>" + pointsHtml() +
                (reviewing ? "" : dots(index)) + nav(index);
        } else if (step.type === "intro") {
            card.className = "tm-card tm-center";
            card.innerHTML =
                shapesHtml() +
                '<h2 id="tmTourTitle">Welcome to TaskMaster' + (CFG.username ? ", " + escapeHtml(CFG.username) : "") + "! 👋</h2>" +
                "<p>Let's take a quick tour (about 2 minutes). We'll zoom into each part of the app and show you how it works: tasks, streaks, goals, the leaderboard and achievements.</p>" +
                '<div class="tm-actions tm-stack">' +
                '<button type="button" class="tm-btn tm-primary" data-tour-act="next">Start the tour <i class="fas fa-arrow-right"></i></button>' +
                '<button type="button" class="tm-btn tm-ghost" data-tour-act="skip">I\'ve used TaskMaster before. Skip</button>' +
                "</div>";
        } else if (step.type === "outro") {
            // The question: anything unclear? Pick a topic to see it again.
            card.className = "tm-card tm-center tm-wide";
            card.innerHTML =
                '<div class="tm-finish"><i class="fas fa-check"></i></div>' +
                '<h2 id="tmTourTitle">Did that all make sense?</h2>' +
                "<p>If something wasn't clear, pick a topic to see it again. You'll come right back here afterwards.</p>" +
                topicsHtml() +
                '<div class="tm-actions tm-stack">' +
                '<button type="button" class="tm-btn tm-primary" data-tour-act="first-task"><i class="fas fa-thumbs-up"></i> Yes, all clear! Create my first task</button>' +
                '<button type="button" class="tm-btn tm-ghost" data-tour-act="finish">Close the tour</button>' +
                "</div>";
        } else {
            card.className = "tm-card";
            card.innerHTML = header(step, index) +
                '<h3 id="tmTourTitle">' + step.title + "</h3>" +
                "<p>" + step.text + "</p>" + (reviewing ? "" : dots(index)) + nav(index);
        }
        card.classList.remove("pop");
        void card.offsetWidth;
        card.classList.add("pop");
        card.focus({ preventScroll: true });
    }

    function pageName(p) {
        return { dashboard: "Dashboard", goals: "Goals", leaderboard: "Leaderboard", profile: "Profile" }[p] || p;
    }
    function escapeHtml(s) {
        return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
    }

    // ---------- Spotlight geometry ----------
    function rectFor(el, shape) {
        const r = el.getBoundingClientRect();
        const pad = 8;
        let x = r.left - pad, y = r.top - pad, w = r.width + pad * 2, h = r.height + pad * 2;
        if (shape === "circle") {
            const d = Math.max(w, h);
            x -= (d - w) / 2; y -= (d - h) / 2; w = h = d;
        }
        return { x: x, y: y, w: w, h: h };
    }

    function placeSpot(rect, shape, zoomFrom) {
        const radius = shape === "circle" ? "50%" : shape === "pill" ? "999px" : "18px";
        spot.style.borderRadius = radius;
        if (zoomFrom && !reduceMotion) {
            // Start zoomed out around the target, then zoom in.
            const k = 1.9;
            spot.classList.add("instant");
            spot.style.left = (rect.x - rect.w * (k - 1) / 2) + "px";
            spot.style.top = (rect.y - rect.h * (k - 1) / 2) + "px";
            spot.style.width = rect.w * k + "px";
            spot.style.height = rect.h * k + "px";
            void spot.offsetWidth;
            spot.classList.remove("instant");
        }
        spot.style.left = rect.x + "px";
        spot.style.top = rect.y + "px";
        spot.style.width = rect.w + "px";
        spot.style.height = rect.h + "px";
    }

    function hideSpot() {
        spot.style.left = window.innerWidth / 2 + "px";
        spot.style.top = window.innerHeight / 2 + "px";
        spot.style.width = "0px";
        spot.style.height = "0px";
        spot.style.borderRadius = "50%";
    }

    function placeCard(rect) {
        const vw = window.innerWidth, vh = window.innerHeight, gap = 18;
        card.style.left = card.style.top = "";
        if (vw < 640) { card.classList.add("tm-sheet"); return; }
        card.classList.remove("tm-sheet");
        const cw = card.offsetWidth, ch = card.offsetHeight;
        let left, top;
        if (rect.y + rect.h + gap + ch < vh) {            // below
            top = rect.y + rect.h + gap; left = rect.x + rect.w / 2 - cw / 2;
        } else if (rect.y - gap - ch > 0) {                // above
            top = rect.y - gap - ch; left = rect.x + rect.w / 2 - cw / 2;
        } else if (rect.x + rect.w + gap + cw < vw) {      // right
            left = rect.x + rect.w + gap; top = rect.y + rect.h / 2 - ch / 2;
        } else if (rect.x - gap - cw > 0) {                // left
            left = rect.x - gap - cw; top = rect.y + rect.h / 2 - ch / 2;
        } else {
            // A big area with no room around it: pin the card to the top or bottom edge,
            // whichever hides less of the highlighted part.
            const overlap = function (t) { return Math.max(0, Math.min(t + ch, rect.y + rect.h) - Math.max(t, rect.y)); };
            const atTop = 12, atBottom = vh - ch - 12;
            top = overlap(atTop) <= overlap(atBottom) ? atTop : atBottom;
            left = vw - cw - 24;
        }
        card.style.left = Math.max(12, Math.min(left, vw - cw - 12)) + "px";
        card.style.top = Math.max(12, Math.min(top, vh - ch - 12)) + "px";
    }

    let repositionFrame = null;
    function reposition() {
        if (!root || !target) return;
        cancelAnimationFrame(repositionFrame);
        repositionFrame = requestAnimationFrame(function () {
            const step = STEPS[current];
            const rect = rectFor(target, step.shape);
            spot.classList.add("instant");
            placeSpot(rect, step.shape, false);
            placeCard(rect);
            requestAnimationFrame(function () { spot && spot.classList.remove("instant"); });
        });
    }

    // ---------- Flow ----------
    function show(index, direction) {
        const step = STEPS[index];
        if (!step) return finish(false);
        direction = direction || (index >= current ? 1 : -1);
        if (step.type === "outro" || step.type === "intro") reviewing = false;
        if (step.page !== page) {
            // Continue on another page.
            save(index);
            const url = CFG.urls[step.page];
            card.className = "tm-card tm-center";
            card.innerHTML = '<p class="tm-going"><i class="fas fa-circle-notch fa-spin"></i> Taking you to ' + pageName(step.page) + "…</p>";
            hideSpot();
            window.location.href = url + (url.indexOf("?") >= 0 ? "&" : "?") + "tour=continue";
            return;
        }
        if (!step.target) {
            save(index);
            current = index;
            target = null;
            hideSpot();
            renderCard(step, index);
            card.style.left = card.style.top = "";
            return;
        }
        const el = document.querySelector(step.target);
        if (!el || !el.getClientRects().length) {
            // Not on this page (e.g. hidden on small screens): keep going in the same direction.
            return show(Math.max(0, index + direction), direction);
        }
        save(index);
        current = index;
        target = el;
        renderCard(step, index);
        card.style.visibility = "hidden";
        if (window.innerWidth < 640) {
            // Phones: the card is a sheet along the bottom, so center the target in the
            // space above it (and below the pinned top bar) instead of in the whole screen.
            card.classList.add("tm-sheet");
            const topBar = 64, sheet = card.offsetHeight + 16;
            const r = el.getBoundingClientRect();
            const room = window.innerHeight - sheet - topBar;
            const wantTop = topBar + Math.max(8, (room - r.height) / 2);
            window.scrollBy({ top: r.top - wantTop, behavior: reduceMotion ? "auto" : "smooth" });
        } else {
            el.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
        }
        setTimeout(function () {
            if (!root || current !== index) return;
            const rect = rectFor(el, step.shape);
            placeSpot(rect, step.shape, true);
            placeCard(rect);
            card.style.visibility = "";
        }, reduceMotion ? 0 : 380);
    }

    function finish(skipped) {
        clear();
        report(skipped);
        destroy();
    }

    function onClick(event) {
        const btn = event.target.closest("[data-tour-act]");
        if (!btn) return;
        const act = btn.dataset.tourAct;
        if (act === "next") show(current + 1);
        else if (act === "back") show(Math.max(0, current - 1));
        else if (act === "skip") finish(true);
        else if (act === "finish") finish(false);
        else if (act === "first-task") { finish(false); window.location.href = CFG.urls.newTask; }
        else if (act === "review") { reviewing = true; show(Number(btn.dataset.step)); }
        else if (act === "to-question") backToQuestion();
    }

    const QUESTION = STEPS.length - 1;   // the outro step
    function backToQuestion() {
        reviewing = false;
        show(QUESTION);
    }

    function onKey(event) {
        if (!root) return;
        const type = STEPS[current] && STEPS[current].type;
        const normalStep = type !== "intro" && type !== "outro";
        if (event.key === "Escape") { finish(true); }
        else if (event.key === "ArrowRight" && normalStep) { reviewing ? backToQuestion() : show(current + 1); }
        else if (event.key === "ArrowLeft" && normalStep && !reviewing && current > 0) { show(current - 1); }
    }

    function start(index) {
        function open() {
            if (root) return;   // already running
            build();
            show(index);
        }
        // Take a turn so the tour never opens on top of an achievement popup or a form.
        if (window.TMOverlay) window.TMOverlay.request("tour", window.TMOverlay.PRIORITY.tour, open);
        else open();
    }

    // ---------- Entry points ----------
    const state = load();
    const wanted = params.get("tour");
    reviewing = !!(state && state.review && wanted !== "start");

    if (wanted === "start") {
        if (page !== "dashboard") { save(0); window.location.href = CFG.urls.dashboard + "?tour=continue"; return; }
        start(0);
    } else if (state && typeof state.step === "number") {
        const step = STEPS[state.step];
        if (step && step.page === page) {
            start(state.step);
        } else if (step) {
            // The user wandered off mid-tour: offer to pick it up again.
            const chip = document.createElement("div");
            chip.className = "tm-resume";
            chip.innerHTML = '<button type="button" data-resume><i class="fas fa-route"></i> Resume tour</button><button type="button" data-end aria-label="End tour">&times;</button>';
            document.body.appendChild(chip);
            chip.querySelector("[data-resume]").addEventListener("click", function () { window.location.href = CFG.urls[step.page] + "?tour=continue"; });
            chip.querySelector("[data-end]").addEventListener("click", function () { chip.remove(); clear(); report(true); });
        }
    } else if (CFG.autostart && page === "dashboard") {
        start(0);   // the overlay coordinator decides when (after the page has loaded)
    }

    window.TaskMasterTour = { start: function () { clear(); start(0); } };
})();
