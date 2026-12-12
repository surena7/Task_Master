/* Tell the server this device's time zone (e.g. "Asia/Tehran"), so the times you type
 * and the times you see are on your own clock. Loaded in <head> of every page. */
(function () {
    try {
        var zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
        if (!zone) return;
        var current = (document.cookie.match(/(?:^|;\s*)tm_tz=([^;]*)/) || [])[1];
        if (current && decodeURIComponent(current) === zone) return;
        document.cookie = "tm_tz=" + zone + "; path=/; max-age=31536000; SameSite=Lax";   // zone names only use A-Z, a-z, _, -, +, /
        // First visit to an app page: it was drawn before the server knew the zone, so load it
        // again with the right times. Only once, and as a fresh GET (never re-sends a form).
        if (!current && /\/dashboard\//.test(location.pathname) && !sessionStorage.getItem("tm_tz_reloaded")) {
            sessionStorage.setItem("tm_tz_reloaded", "1");
            location.replace(location.href);
        }
    } catch (e) { /* old browser: the site's default time zone is used */ }
})();
