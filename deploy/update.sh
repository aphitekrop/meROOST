#!/usr/bin/env bash
# Обновление до новой версии. Загрузите архив на сервер и выполните:
#     unzip -o socnet-vX.zip && bash socnet/deploy/update.sh
# Перед обновлением делается резервная копия. Данные и настройки не трогаются.
set -euo pipefail
[ -f /etc/cron.daily/socnet-backup ] && /etc/cron.daily/socnet-backup
bash "$(dirname "$0")/install.sh"
# После успешной установки. Используем то же окружение, что и служба backend.
# При выключенном/ненастроенном FCM команда ничего не отправляет.
systemd-run --quiet --wait --pipe --collect --uid=socnet \
  --property=RuntimeMaxSec=120 \
  --property=WorkingDirectory=/opt/socnet/app/backend \
  --property=EnvironmentFile=/opt/socnet/data/socnet.env \
  /opt/socnet/app/backend/.venv/bin/python -m app.cli android-update-push \
  || echo "Android push об обновлении не отправлены; проверьте настройку FCM."
