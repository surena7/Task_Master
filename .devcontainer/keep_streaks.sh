#!/usr/bin/env bash
# Keeps the demo players' streak flames going: brings them up to date every hour.
# Started by start.sh. Real accounts are never changed.
cd "$(dirname "$0")/.."
while true; do
    python manage.py seed_test_users --refresh
    sleep 3600
done
