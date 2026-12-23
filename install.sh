#!/bin/sh
# Инсталира бота като systemd услуга. Пуска се на сървъра от deploy.sh, като root.
# Папката data/ (страйковете) не се пипа при обновяване.
set -eu

SRC=$(cd "$(dirname "$0")" && pwd)
APP=/opt/hacktues-team-bot
SERVICE=hacktues-team-bot

if ! command -v apt-get >/dev/null; then
    echo "Нужен е Debian или Ubuntu контейнер." >&2
    exit 1
fi
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv

id "$SERVICE" >/dev/null 2>&1 || useradd --system --home-dir "$APP" --shell /usr/sbin/nologin "$SERVICE"
install -d -m 755 "$APP"
install -d -m 700 -o "$SERVICE" -g "$SERVICE" "$APP/data"
install -m 644 "$SRC/bot.py" "$SRC/strikes.py" "$SRC/requirements.txt" "$APP/"
install -m 640 -g "$SERVICE" "$SRC/.env" "$APP/.env"
[ ! -f "$SRC/names.json" ] || install -m 640 -g "$SERVICE" "$SRC/names.json" "$APP/names.json"

[ -x "$APP/venv/bin/pip" ] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt"

cat > "/etc/systemd/system/$SERVICE.service" <<UNIT
[Unit]
Description=Hack TUES Team Bot
Wants=network-online.target
After=network-online.target

[Service]
User=$SERVICE
WorkingDirectory=$APP
Environment=PYTHONUNBUFFERED=1
ExecStart=$APP/venv/bin/python bot.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable -q "$SERVICE"
systemctl restart "$SERVICE"
sleep 6
journalctl -u "$SERVICE" -n 15 --no-pager
systemctl is-active "$SERVICE"
