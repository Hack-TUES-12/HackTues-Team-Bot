#!/bin/sh
# Качва бота заедно с .env на сървър по SSH и го пуска като услуга.
# Употреба: ./deploy.sh root@192.168.1.50
set -eu

HOST=${1:?"Употреба: ./deploy.sh потребител@адрес"}
cd "$(dirname "$0")"
[ -s .env ] || { echo "Няма .env файл." >&2; exit 1; }

set -- bot.py strikes.py requirements.txt install.sh .env
[ ! -f names.json ] || set -- "$@" names.json

DIR=$(tar czf - "$@" |
    ssh "$HOST" 'umask 077; d=$(mktemp -d) && tar xzf - -C "$d" && echo "$d"')
case $DIR in /*) ;; *) echo "Качването не успя." >&2; exit 1 ;; esac

# -t, за да може sudo да поиска парола. Временното копие с .env се трие винаги.
ssh -t "$HOST" "if [ \$(id -u) = 0 ]; then sh $DIR/install.sh; else sudo sh $DIR/install.sh; fi; rc=\$?; rm -rf $DIR; exit \$rc"
