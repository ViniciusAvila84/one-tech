#!/bin/bash
set -Eeuo pipefail
umask 077

repo=https://github.com/ViniciusAvila84/one-tech.git
branch=main
root=/opt/onetech-auto
env_file=/opt/onetech/.env.production
backup_root=/var/backups/onetech
site=https://srv2259086.hstgr.cloud

mkdir -p "$root/releases" "$backup_root"
revision=$(git ls-remote --exit-code --heads "$repo" "refs/heads/$branch" | awk 'NR == 1 {print $1}')
if [[ ! "$revision" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Não foi possível determinar a revisão remota." >&2
    exit 1
fi

if [[ -f "$root/current" ]] && [[ $(<"$root/current") == "$revision" ]]; then
    echo "A revisão $revision já está publicada."
    exit 0
fi
if [[ -f "$root/failed" ]] && [[ $(<"$root/failed") == "$revision" ]]; then
    echo "A revisão $revision falhou anteriormente; verifique o journal antes de tentar novamente." >&2
    exit 1
fi

trap 'status=$?; if (( status != 0 )); then printf "%s\n" "$revision" > "$root/failed"; echo "Falha na publicação de $revision. Consulte o journal e os backups." >&2; fi' EXIT

release="$root/releases/$revision"
if [[ ! -d "$release/.git" ]]; then
    mkdir "$release"
    git -C "$release" init -q
    git -C "$release" remote add origin "$repo"
    git -C "$release" fetch --quiet --depth=1 origin "$revision"
    git -C "$release" checkout --quiet --detach FETCH_HEAD
fi
if [[ $(git -C "$release" rev-parse HEAD) != "$revision" ]]; then
    echo "A revisão baixada não corresponde à revisão solicitada." >&2
    exit 1
fi
cd "$release"
export ONETECH_IMAGE="onetech-web:$revision"
compose=(docker compose --project-name onetech --env-file "$env_file")
"${compose[@]}" config --quiet
"${compose[@]}" build web
docker run --rm -e DJANGO_DEBUG=True -e DB_ENGINE=sqlite -e DB_NAME=/tmp/onetech-test.sqlite3 \
    "$ONETECH_IMAGE" python manage.py test

backup="$backup_root/$(date -u +%Y%m%dT%H%M%SZ)-$revision"
mkdir "$backup"
docker exec onetech-db-1 sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
    > "$backup/postgres.dump"
docker run --rm --user 0:0 --volume onetech_media_data:/media:ro --entrypoint tar \
    "$ONETECH_IMAGE" -C /media -czf - . > "$backup/media.tar.gz"
test -s "$backup/postgres.dump"
test -s "$backup/media.tar.gz"

"${compose[@]}" run --rm -T --no-deps web python manage.py migrate --noinput
"${compose[@]}" run --rm -T --no-deps web python manage.py collectstatic --noinput --verbosity 0
"${compose[@]}" up -d --no-deps web

healthy=false
for attempt in {1..12}; do
    if curl --fail --silent --show-error --max-time 10 "$site/login/" -o /dev/null \
        && curl --fail --silent --show-error --max-time 10 "$site/static/core/css/app.css" -o /dev/null; then
        healthy=true
        break
    fi
    sleep 5
done
if [[ "$healthy" != true ]]; then
    echo "A verificação HTTPS da aplicação falhou." >&2
    exit 1
fi

install -m 700 deploy/auto-update.sh /usr/local/sbin/onetech-auto-deploy.new
mv -f /usr/local/sbin/onetech-auto-deploy.new /usr/local/sbin/onetech-auto-deploy
printf '%s\n' "$revision" > "$root/current"
trap - EXIT
echo "Revisão $revision publicada. Backup: $backup"
