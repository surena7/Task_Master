#!/usr/bin/env bash
# Starts TaskMaster inside a GitHub Codespace with debug pages off and makes it public.
# Runs by itself each time the codespace starts. To restart it by hand:  bash .devcontainer/start.sh
set -u
cd "$(dirname "$0")/.."
mkdir -p live

# The site's own secret key, made once and kept in this codespace only (git-ignored).
[ -f .secret_key ] || python -c "import secrets; print(secrets.token_urlsafe(64))" > .secret_key

# Keys for phone/computer reminder notifications, made once (git-ignored).
[ -f vapid_keys.json ] || python manage.py generate_vapid_keys > /dev/null

DOMAIN="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
LINK="https://${CODESPACE_NAME:-localhost}-8000.${DOMAIN}"

export DJANGO_SECRET_KEY="$(cat .secret_key)"
export DJANGO_DEBUG=0
export DJANGO_ALLOWED_HOSTS=".${DOMAIN},localhost,127.0.0.1"
export DJANGO_CSRF_TRUSTED_ORIGINS="https://*.${DOMAIN}"
export DJANGO_BEHIND_PROXY=1
export DJANGO_SSL_REDIRECT=0           # the public link is already https
export TASKMASTER_REMINDERS_AUTORUN=1  # send due reminders while it runs
export SITE_URL="$LINK"                # for links in reminder emails
export PYTHONIOENCODING=utf-8

python manage.py migrate --noinput > live/migrate.log 2>&1 || { echo "Database setup failed, see live/migrate.log"; exit 1; }

# Stop an older copy (after a restart), then run the site in the background.
pkill -f "manage.py runserver 0.0.0.0:8000" 2>/dev/null
setsid nohup python manage.py runserver 0.0.0.0:8000 --insecure --noreload > live/server.log 2>&1 < /dev/null &

# Demo players keep their streaks (brought up to date now and every hour).
pkill -f "keep_streaks.sh" 2>/dev/null
setsid nohup bash .devcontainer/keep_streaks.sh > live/streaks.log 2>&1 < /dev/null &

# Anyone with the link may open it (by default only you could).
if [ -n "${CODESPACE_NAME:-}" ]; then
    for i in 1 2 3 4 5 6; do
        gh codespace ports visibility 8000:public -c "$CODESPACE_NAME" > /dev/null 2>&1 && PUBLIC=1 && break
        sleep 5
    done
fi

echo "$LINK" > live/current_link.txt
echo
echo "  =============================================================="
echo "   TaskMaster is running. Share this link:"
echo
echo "     $LINK"
echo
if [ -z "${PUBLIC:-}" ]; then
echo "   One more step: open the PORTS tab, right-click port 8000,"
echo "   Port Visibility -> Public. (Until then only you can open it.)"
fi
echo "   Admin: $LINK/admin/"
echo "  =============================================================="
echo
