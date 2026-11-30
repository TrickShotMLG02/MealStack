#!/bin/sh
set -eu

if [ "${1:-}" = "runserver" ]; then
    until uv run python manage.py migrate --noinput; do
        echo "Database is unavailable; retrying migrations in ${DB_RETRY_INTERVAL:-5} seconds."
        sleep "${DB_RETRY_INTERVAL:-5}"
    done

    shift
    if [ "${RUNSERVER_RELOAD:-0}" = "1" ]; then
        exec uv run python manage.py runserver "$@"
    fi
    exec uv run python manage.py runserver --noreload "$@"
fi

exec uv run python manage.py "$@"
