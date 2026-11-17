#!/usr/bin/env bash
# Separate from SSH authentication; an alert failure never blocks login.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then echo "Запустите под root."; exit 1; fi
ALERT_SOURCE_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
install -d -m 755 /opt/roost-ssh-alerts
install -m 755 "$ALERT_SOURCE_DIR/monitor.py" /opt/roost-ssh-alerts/monitor.py
if [ ! -f /etc/roost-ssh-alerts/config.json ]; then
  python3 /opt/roost-ssh-alerts/monitor.py configure "$@"
fi
python3 /opt/roost-ssh-alerts/monitor.py test
install -m 644 "$ALERT_SOURCE_DIR/roost-ssh-alerts.service" /etc/systemd/system/roost-ssh-alerts.service
install -m 644 "$ALERT_SOURCE_DIR/roost-ssh-alerts.timer" /etc/systemd/system/roost-ssh-alerts.timer
systemctl daemon-reload
systemctl enable --now roost-ssh-alerts.timer
systemctl start roost-ssh-alerts.service
echo "Монитор установлен. Конфигурация SSH и доступ к серверу не изменены."
