/* TaskMaster date & time picker.
 *
 * Turns every <input type="datetime-local"> and <input type="date"> on the page
 * into a friendly button that opens a calendar (plus an interactive clock for
 * date + time fields). The original input stays in the form and keeps holding
 * the value in the format Django expects ("2026-11-26T21:01" or "2026-11-26").
 *
 * Optional attributes on the input:
 *   data-dtp-future   warn when the chosen moment is already in the past
 *   data-dtp-off      leave this input alone (keep the browser's own picker)
 */
(function () {
    "use strict";

    const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    const MON = MONTHS.map(function (m) { return m.slice(0, 3); });
    const DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const WEEK_START = 1; // Monday
    const WEEKDAYS = [1, 2, 3, 4, 5, 6, 0].map(function (d) { return DAY[d].slice(0, 2); });

    // ---------- small helpers ----------
    function pad(n) { return String(n).padStart(2, "0"); }
    function parse(value) {
        const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(value || "");
        if (!m) return null;
        return { y: +m[1], mo: +m[2] - 1, d: +m[3], h: m[4] != null ? +m[4] : 9, mi: m[5] != null ? +m[5] : 0 };
    }
    function toValue(s, withTime) {
        const date = s.y + "-" + pad(s.mo + 1) + "-" + pad(s.d);
        return withTime ? date + "T" + pad(s.h) + ":" + pad(s.mi) : date;
    }
    function asDate(s, withTime) { return new Date(s.y, s.mo, s.d, withTime ? s.h : 0, withTime ? s.mi : 0); }
    function daysIn(y, m) { return new Date(y, m + 1, 0).getDate(); }
    function to12(h) { return { h12: h % 12 || 12, pm: h >= 12 }; }
    function from12(h12, pm) { return (h12 % 12) + (pm ? 12 : 0); }
    function fmtTime(s) { const t = to12(s.h); return t.h12 + ":" + pad(s.mi) + " " + (t.pm ? "PM" : "AM"); }
    function fmtDate(s) { return DAY[asDate(s).getDay()] + ", " + MON[s.mo] + " " + s.d + ", " + s.y; }
    function startOfDay(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
    function relative(s, withTime) {
        const days = Math.round((startOfDay(asDate(s)) - startOfDay(new Date())) / 86400000);
        let text = days === 0 ? "Today" : days === 1 ? "Tomorrow" : days === -1 ? "Yesterday"
            : days > 1 ? "In " + days + " days" : Math.abs(days) + " days ago";
        if (withTime && days === 0) {
            const mins = Math.round((asDate(s, true) - new Date()) / 60000);
            if (mins > 0 && mins < 60) text = "In " + mins + " min";
            else if (mins >= 60 && mins < 24 * 60) text = "In " + Math.round(mins / 60) + " h";
            else if (mins <= 0) text = "Earlier today";
        }
        return text;
    }
    function el(tag, cls, html) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (html != null) e.innerHTML = html;
        return e;
    }
    function fire(input) {
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
    }

    // ---------- one enhanced field ----------
    function Field(input) {
        this.input = input;
        this.withTime = input.type === "datetime-local";
        this.future = input.hasAttribute("data-dtp-future");
        const label = input.id && document.querySelector('label[for="' + input.id + '"]');
        this.title = label ? label.textContent.replace(/[:*]/g, "").trim() : (this.withTime ? "Date & time" : "Date");

        const wrap = el("div", "dtp-field");
        input.parentNode.insertBefore(wrap, input);
        this.trigger = el("button", "dtp-trigger");
        this.trigger.type = "button";
        this.trigger.setAttribute("aria-haspopup", "dialog");
        wrap.appendChild(this.trigger);
        wrap.appendChild(input);
        input.classList.add("dtp-native");
        input.tabIndex = -1;
        input.setAttribute("aria-hidden", "true");

        const self = this;
        this.trigger.addEventListener("click", function (e) {
            if (e.target.closest(".dtp-clear")) { e.stopPropagation(); self.set(""); return; }
            Picker.open(self);
        });
        if (label) label.addEventListener("click", function (e) { e.preventDefault(); self.trigger.focus(); });
        // If someone else changes the value (e.g. a reset), keep the button in sync.
        input.addEventListener("change", function () { self.render(); });
        input._dtp = this;
        this.render();
    }
    Field.prototype.state = function () { return parse(this.input.value); };
    Field.prototype.set = function (value) {
        this.input.value = value;
        fire(this.input);
        this.render();
    };
    Field.prototype.render = function () {
        const s = this.state();
        const icon = this.withTime ? "fa-calendar-alt" : "fa-calendar-day";
        if (!s) {
            this.trigger.classList.add("empty");
            this.trigger.classList.remove("past");
            this.trigger.innerHTML = '<span class="dtp-ico"><i class="fas ' + icon + '"></i></span>' +
                '<span class="dtp-text">' + (this.withTime ? "Pick a date & time" : "Pick a date") + "</span>";
            this.trigger.setAttribute("aria-label", this.title + ": not set");
            return;
        }
        const main = this.withTime ? fmtDate(s) + " · " + fmtTime(s) : fmtDate(s);
        const past = this.future && asDate(s, this.withTime) < new Date();
        this.trigger.classList.remove("empty");
        this.trigger.classList.toggle("past", past);
        this.trigger.innerHTML = '<span class="dtp-ico"><i class="fas ' + icon + '"></i></span>' +
            '<span class="dtp-text">' + main + "<small>" + (past ? "⚠ Already passed · " : "") + relative(s, this.withTime) + "</small></span>" +
            (this.input.required ? "" : '<span class="dtp-clear" title="Clear" aria-label="Clear">&times;</span>');
        this.trigger.setAttribute("aria-label", this.title + ": " + main);
    };

    // ---------- the shared popup ----------
    const Picker = {
        field: null, draft: null, view: null, mode: "days", clock: "hours", angle: 0, pop: null, backdrop: null,

        build: function () {
            this.backdrop = el("div", "dtp-backdrop");
            this.pop = el("div", "dtp-pop");
            this.pop.setAttribute("role", "dialog");
            this.pop.setAttribute("aria-modal", "true");
            document.body.appendChild(this.backdrop);
            document.body.appendChild(this.pop);
            const self = this;
            this.backdrop.addEventListener("click", function () { self.close(false); });
            this.pop.addEventListener("click", function (e) { self.onClick(e); });
            this.pop.addEventListener("keydown", function (e) { self.onKey(e); });
            window.addEventListener("resize", function () { if (self.field) self.position(); });
        },

        open: function (field) {
            if (!this.pop) this.build();
            this.field = field;
            const now = new Date();
            let draft = field.state();
            if (!draft) {
                // Default: today, at the next full hour.
                const next = new Date(now.getTime() + 60 * 60000);
                draft = { y: now.getFullYear(), mo: now.getMonth(), d: now.getDate(), h: next.getHours(), mi: 0 };
                if (next.getDate() !== now.getDate()) { draft.y = next.getFullYear(); draft.mo = next.getMonth(); draft.d = next.getDate(); }
            }
            this.draft = draft;
            this.view = { y: draft.y, m: draft.mo };
            this.mode = "days";
            this.clock = "hours";
            this.angle = this.targetAngle();
            this.pop.classList.toggle("date-only", !field.withTime);
            this.pop.dataset.tab = "date";
            this.render();
            this.pop.style.visibility = "hidden";
            this.pop.classList.add("show");
            this.position();
            this.pop.style.visibility = "";
            this.backdrop.classList.add("show");
            field.trigger.classList.add("open");
            const sel = this.pop.querySelector(".dtp-day.sel") || this.pop.querySelector(".dtp-day:not(.other)");
            if (sel) sel.focus({ preventScroll: true });
        },

        close: function (apply) {
            if (!this.field) return;
            if (apply) this.field.set(toValue(this.draft, this.field.withTime));
            this.pop.classList.remove("show");
            this.backdrop.classList.remove("show");
            this.field.trigger.classList.remove("open");
            this.field.trigger.focus({ preventScroll: true });
            this.field = null;
        },

        position: function () {
            if (window.innerWidth <= 640) { this.pop.style.left = this.pop.style.top = ""; return; }
            const r = this.field.trigger.getBoundingClientRect();
            const w = this.pop.offsetWidth, h = this.pop.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
            let top = r.bottom + 8;
            if (top + h > vh - 12) top = r.top - h - 8 > 12 ? r.top - h - 8 : Math.max(12, vh - h - 12);
            top = Math.max(12, Math.min(top, vh - h - 12));   // always fully on screen
            let left = Math.min(Math.max(12, r.left), vw - w - 12);
            this.pop.style.left = left + "px";
            this.pop.style.top = top + "px";
        },

        // ----- rendering -----
        render: function () {
            const f = this.field, d = this.draft;
            const summary = f.withTime ? fmtDate(d) + " · " + fmtTime(d) : fmtDate(d);
            const past = f.future && asDate(d, f.withTime) < new Date();
            this.pop.setAttribute("aria-label", f.title);
            this.pop.innerHTML =
                '<div class="dtp-head"><span class="dtp-title">' + f.title + '</span><span class="dtp-summary" aria-live="polite">' + summary + "</span></div>" +
                (f.withTime ? '<div class="dtp-tabs"><button type="button" data-act="tab" data-tab="date" class="' + (this.pop.dataset.tab === "date" ? "on" : "") +
                    '"><i class="far fa-calendar"></i> Date</button><button type="button" data-act="tab" data-tab="time" class="' + (this.pop.dataset.tab === "time" ? "on" : "") +
                    '"><i class="far fa-clock"></i> Time</button></div>' : "") +
                '<div class="dtp-body"><div class="dtp-pane dtp-pane-date">' + this.calendarHtml() + "</div>" +
                (f.withTime ? '<div class="dtp-pane dtp-pane-time">' + this.clockHtml() + "</div>" : "") + "</div>" +
                '<div class="dtp-foot"><span class="dtp-warn">' + (past ? '<i class="fas fa-exclamation-triangle"></i> This time has already passed' : "") + "</span>" +
                (f.input.required ? "" : '<button type="button" class="dtp-btn ghost" data-act="clear">Clear</button>') +
                '<button type="button" class="dtp-btn ghost" data-act="cancel">Cancel</button>' +
                '<button type="button" class="dtp-btn primary" data-act="set"><i class="fas fa-check"></i> Set</button></div>';
            if (f.withTime) this.bindClock();
        },

        calendarHtml: function () {
            const v = this.view, d = this.draft, today = new Date();
            let title, grid = "", gridClass = "dtp-grid";
            if (this.mode === "years") {
                const start = v.y - (v.y % 12);
                title = start + " – " + (start + 11);
                gridClass += " years";
                for (let y = start; y < start + 12; y++) {
                    grid += '<button type="button" class="dtp-cell' + (y === d.y ? " sel" : "") + '" data-act="year" data-y="' + y + '">' + y + "</button>";
                }
            } else if (this.mode === "months") {
                title = String(v.y);
                gridClass += " months";
                MON.forEach(function (name, m) {
                    grid += '<button type="button" class="dtp-cell' + (m === d.mo && v.y === d.y ? " sel" : "") + '" data-act="month" data-m="' + m + '">' + name + "</button>";
                });
            } else {
                title = MONTHS[v.m] + " " + v.y;
                WEEKDAYS.forEach(function (w) { grid += '<span class="dtp-wd">' + w + "</span>"; });
                const first = new Date(v.y, v.m, 1);
                const offset = (first.getDay() - WEEK_START + 7) % 7;
                const todayStart = startOfDay(today);
                for (let i = 0; i < 42; i++) {
                    const day = new Date(v.y, v.m, 1 - offset + i);
                    const cls = ["dtp-day"];
                    if (day.getMonth() !== v.m) cls.push("other");
                    if (+day === +todayStart) cls.push("today");
                    if (day.getFullYear() === d.y && day.getMonth() === d.mo && day.getDate() === d.d) cls.push("sel");
                    if (this.field.future && day < todayStart) cls.push("past");
                    grid += '<button type="button" class="' + cls.join(" ") + '" data-act="day" data-y="' + day.getFullYear() + '" data-m="' + day.getMonth() +
                        '" data-d="' + day.getDate() + '" aria-label="' + DAY[day.getDay()] + ", " + MONTHS[day.getMonth()] + " " + day.getDate() + '"' +
                        (cls.indexOf("sel") >= 0 ? ' aria-pressed="true"' : "") + ' tabindex="' + (cls.indexOf("sel") >= 0 ? 0 : -1) + '">' + day.getDate() + "</button>";
                }
            }
            return '<div class="dtp-cal-nav">' +
                '<button type="button" class="dtp-nav-arrow" data-act="prev" aria-label="Previous"><i class="fas fa-chevron-left"></i></button>' +
                '<button type="button" data-act="zoom" title="Choose ' + (this.mode === "days" ? "month" : "year") + '">' + title + "</button>" +
                '<button type="button" class="dtp-nav-arrow" data-act="next" aria-label="Next"><i class="fas fa-chevron-right"></i></button></div>' +
                '<div class="' + gridClass + '">' + grid + "</div>" +
                '<div class="dtp-chips">' +
                '<button type="button" class="dtp-chip" data-act="quick-date" data-days="0">Today</button>' +
                '<button type="button" class="dtp-chip" data-act="quick-date" data-days="1">Tomorrow</button>' +
                '<button type="button" class="dtp-chip" data-act="quick-date" data-days="monday">Next Monday</button>' +
                '<button type="button" class="dtp-chip" data-act="quick-date" data-days="7">In a week</button></div>';
        },

        clockHtml: function () {
            const d = this.draft, t = to12(d.h), hours = this.clock === "hours";
            let ticks = "";
            if (!hours) {
                for (let i = 0; i < 60; i++) {
                    if (i % 5 === 0) continue;
                    const a = i * 6 * Math.PI / 180;
                    ticks += '<circle class="dtp-dot" cx="' + (Math.sin(a) * 100).toFixed(1) + '" cy="' + (-Math.cos(a) * 100).toFixed(1) + '" r="1.4"/>';
                }
            }
            for (let i = 0; i < 12; i++) {
                const a = i * 30 * Math.PI / 180;
                const label = hours ? (i === 0 ? 12 : i) : pad(i * 5);
                const on = hours ? (t.h12 % 12) === i : d.mi === i * 5;
                ticks += '<text class="dtp-tick' + (on ? " on" : "") + '" x="' + (Math.sin(a) * 84).toFixed(1) + '" y="' + (-Math.cos(a) * 84).toFixed(1) + '">' + label + "</text>";
            }
            const exactMinute = !hours && d.mi % 5 !== 0;
            return '<div class="dtp-digital">' +
                '<button type="button" class="dtp-num' + (hours ? " on" : "") + '" data-act="mode-hours" aria-label="Hours">' + pad(t.h12) + "</button>" +
                '<span class="dtp-colon">:</span>' +
                '<button type="button" class="dtp-num' + (hours ? "" : " on") + '" data-act="mode-minutes" aria-label="Minutes">' + pad(d.mi) + "</button>" +
                '<div class="dtp-ampm" role="group" aria-label="AM or PM">' +
                '<button type="button" data-act="am" class="' + (t.pm ? "" : "on") + '" aria-pressed="' + !t.pm + '">AM</button>' +
                '<button type="button" data-act="pm" class="' + (t.pm ? "on" : "") + '" aria-pressed="' + t.pm + '">PM</button></div></div>' +
                '<svg class="dtp-clock" viewBox="-120 -120 240 240" tabindex="0" role="slider" aria-label="' + (hours ? "Hour" : "Minute") +
                '" aria-valuemin="' + (hours ? 1 : 0) + '" aria-valuemax="' + (hours ? 12 : 59) + '" aria-valuenow="' + (hours ? t.h12 : d.mi) + '">' +
                '<circle class="dtp-face" r="112"/>' +
                '<g class="dtp-hand-group" style="transform: rotate(' + this.angle + 'deg)">' +
                '<line class="dtp-hand" x1="0" y1="0" x2="0" y2="-84"/><circle class="dtp-knob" cx="0" cy="-84" r="17"/>' +
                (exactMinute ? '<circle class="dtp-knob-dot" cx="0" cy="-84" r="3"/>' : "") + "</g>" +
                '<circle class="dtp-center" r="4"/>' + ticks + "</svg>" +
                '<div class="dtp-hint">' + (hours ? "Drag or tap to pick the hour" : "Drag for any minute, e.g. 9:01") + "</div>" +
                '<div class="dtp-chips" style="justify-content:center;">' +
                [[9, 0, "9:00 AM"], [12, 0, "Noon"], [18, 0, "6:00 PM"], [21, 0, "9:00 PM"], [23, 59, "11:59 PM"]].map(function (p) {
                    return '<button type="button" class="dtp-chip" data-act="quick-time" data-h="' + p[0] + '" data-mi="' + p[1] + '">' + p[2] + "</button>";
                }).join("") + "</div>";
        },

        // The clock hand turns the short way round (11 → 12 doesn't spin backwards).
        targetAngle: function () {
            return this.clock === "hours" ? (to12(this.draft.h).h12 % 12) * 30 : this.draft.mi * 6;
        },
        turnHand: function () {
            const target = this.targetAngle();
            const diff = ((target - this.angle) % 360 + 540) % 360 - 180;
            this.angle += diff;
        },

        bindClock: function () {
            const svg = this.pop.querySelector(".dtp-clock");
            if (!svg) return;
            const self = this;
            let dragging = false;
            function pick(e, done) {
                const r = svg.getBoundingClientRect();
                const x = e.clientX - (r.left + r.width / 2), y = e.clientY - (r.top + r.height / 2);
                const deg = (Math.atan2(x, -y) * 180 / Math.PI + 360) % 360;
                if (self.clock === "hours") {
                    const h12 = Math.round(deg / 30) % 12 || 12;
                    self.draft.h = from12(h12, to12(self.draft.h).pm);
                } else {
                    self.draft.mi = Math.round(deg / 6) % 60;
                }
                self.turnHand();
                if (done && self.clock === "hours") {
                    // Letting go of the hour moves on to the minutes.
                    self.clock = "minutes";
                    self.angle = self.targetAngle();
                    self.refreshTime();
                } else {
                    self.updateClock();   // update in place so the drag isn't interrupted
                }
            }
            svg.addEventListener("pointerdown", function (e) {
                if (!self.field) return;   // popup is closed
                dragging = true;
                svg.setPointerCapture(e.pointerId);
                svg.classList.add("dragging");
                pick(e, false);
            });
            svg.addEventListener("pointermove", function (e) { if (dragging && self.field) pick(e, false); });
            svg.addEventListener("pointerup", function (e) {
                if (!dragging || !self.field) { dragging = false; return; }
                dragging = false;
                svg.classList.remove("dragging");
                pick(e, true);
            });
            svg.addEventListener("pointercancel", function () { dragging = false; svg.classList.remove("dragging"); });
        },

        // Redraw the time pane (used when switching between hours and minutes).
        refreshTime: function () {
            const pane = this.pop.querySelector(".dtp-pane-time");
            if (!pane) return;
            pane.innerHTML = this.clockHtml();
            this.bindClock();
            this.refreshSummary();
            const svg = pane.querySelector(".dtp-clock");
            if (svg) svg.focus({ preventScroll: true });
        },

        // Update the clock without replacing it (keeps an ongoing drag working).
        updateClock: function () {
            const pane = this.pop.querySelector(".dtp-pane-time");
            if (!pane) return;
            const d = this.draft, t = to12(d.h), hours = this.clock === "hours";
            const nums = pane.querySelectorAll(".dtp-num");
            nums[0].textContent = pad(t.h12);
            nums[1].textContent = pad(d.mi);
            const ampm = pane.querySelectorAll(".dtp-ampm button");
            ampm[0].classList.toggle("on", !t.pm); ampm[0].setAttribute("aria-pressed", !t.pm);
            ampm[1].classList.toggle("on", t.pm); ampm[1].setAttribute("aria-pressed", t.pm);
            pane.querySelectorAll(".dtp-tick").forEach(function (tick, i) {
                tick.classList.toggle("on", hours ? (t.h12 % 12) === i : d.mi === i * 5);
            });
            const group = pane.querySelector(".dtp-hand-group");
            group.style.transform = "rotate(" + this.angle + "deg)";
            let dot = group.querySelector(".dtp-knob-dot");
            const exact = !hours && d.mi % 5 !== 0;
            if (exact && !dot) {
                dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
                dot.setAttribute("class", "dtp-knob-dot");
                dot.setAttribute("cx", "0"); dot.setAttribute("cy", "-84"); dot.setAttribute("r", "3");
                group.appendChild(dot);
            } else if (!exact && dot) {
                dot.remove();
            }
            const svg = pane.querySelector(".dtp-clock");
            svg.setAttribute("aria-valuenow", hours ? t.h12 : d.mi);
            this.refreshSummary();
        },
        refreshSummary: function () {
            const f = this.field, d = this.draft;
            this.pop.querySelector(".dtp-summary").textContent = f.withTime ? fmtDate(d) + " · " + fmtTime(d) : fmtDate(d);
            const past = f.future && asDate(d, f.withTime) < new Date();
            this.pop.querySelector(".dtp-warn").innerHTML = past ? '<i class="fas fa-exclamation-triangle"></i> This time has already passed' : "";
        },
        refreshDate: function () {
            this.pop.querySelector(".dtp-pane-date").innerHTML = this.calendarHtml();
            this.refreshSummary();
        },

        setDay: function (y, m, d) {
            this.draft.y = y; this.draft.mo = m; this.draft.d = d;
            this.view = { y: y, m: m };
            this.refreshDate();
        },

        // ----- interaction -----
        onClick: function (e) {
            const b = e.target.closest("[data-act]");
            if (!b || !this.field) return;   // ignore clicks while closed
            const act = b.dataset.act, d = this.draft;
            if (act === "set") return this.close(true);
            if (act === "cancel") return this.close(false);
            if (act === "clear") { const f = this.field; this.close(false); f.set(""); return; }
            if (act === "tab") { this.pop.dataset.tab = b.dataset.tab; this.render(); return; }
            if (act === "day") {
                this.setDay(+b.dataset.y, +b.dataset.m, +b.dataset.d);
                const sel = this.pop.querySelector(".dtp-day.sel");
                if (sel) sel.focus({ preventScroll: true });
                if (this.field.withTime && window.innerWidth <= 640) { this.pop.dataset.tab = "time"; this.render(); }
                return;
            }
            if (act === "prev" || act === "next") {
                const step = act === "next" ? 1 : -1;
                if (this.mode === "days") { const t = new Date(this.view.y, this.view.m + step, 1); this.view = { y: t.getFullYear(), m: t.getMonth() }; }
                else if (this.mode === "months") this.view.y += step;
                else this.view.y += 12 * step;
                return this.refreshDate();
            }
            if (act === "zoom") { this.mode = this.mode === "days" ? "months" : "years"; return this.refreshDate(); }
            if (act === "month") { this.view.m = +b.dataset.m; this.mode = "days"; return this.refreshDate(); }
            if (act === "year") { this.view.y = +b.dataset.y; this.mode = "months"; return this.refreshDate(); }
            if (act === "quick-date") {
                const t = new Date();
                if (b.dataset.days === "monday") t.setDate(t.getDate() + ((8 - t.getDay()) % 7 || 7));
                else t.setDate(t.getDate() + Number(b.dataset.days));
                this.mode = "days";
                return this.setDay(t.getFullYear(), t.getMonth(), t.getDate());
            }
            if (act === "quick-time") {
                d.h = +b.dataset.h; d.mi = +b.dataset.mi;
                this.clock = "minutes"; this.angle = this.targetAngle();
                return this.refreshTime();
            }
            if (act === "mode-hours" || act === "mode-minutes") {
                this.clock = act === "mode-hours" ? "hours" : "minutes";
                this.angle = this.targetAngle();
                return this.refreshTime();
            }
            if (act === "am" || act === "pm") {
                d.h = from12(to12(d.h).h12, act === "pm");
                return this.updateClock();
            }
        },

        onKey: function (e) {
            if (!this.field) return;
            if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); return this.close(false); }
            const t = e.target;
            // Calendar: arrows move the selected day.
            if (t.classList && t.classList.contains("dtp-day")) {
                const moves = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
                if (moves[e.key] != null) {
                    e.preventDefault();
                    const n = new Date(this.draft.y, this.draft.mo, this.draft.d + moves[e.key]);
                    this.setDay(n.getFullYear(), n.getMonth(), n.getDate());
                    const sel = this.pop.querySelector(".dtp-day.sel");
                    if (sel) sel.focus();
                }
                return;
            }
            // Clock: arrows change the hour or the minute by one.
            if (t.classList && t.classList.contains("dtp-clock")) {
                const delta = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key];
                if (delta) {
                    e.preventDefault();
                    if (this.clock === "hours") this.draft.h = (this.draft.h + delta + 24) % 24;
                    else this.draft.mi = (this.draft.mi + delta + 60) % 60;
                    this.turnHand();
                    this.updateClock();
                } else if (e.key === "Enter") {
                    e.preventDefault();
                    if (this.clock === "hours") { this.clock = "minutes"; this.angle = this.targetAngle(); this.refreshTime(); }
                    else this.close(true);
                }
            }
        },
    };

    // ---------- start ----------
    function enhance(root) {
        (root || document).querySelectorAll('input[type="datetime-local"], input[type="date"]').forEach(function (input) {
            if (input._dtp || input.hasAttribute("data-dtp-off")) return;
            new Field(input);
        });
    }
    window.TaskMasterDatePicker = { enhance: enhance };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { enhance(); });
    else enhance();
})();
