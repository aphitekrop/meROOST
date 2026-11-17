#!/usr/bin/env bash
# Обновление до новой версии. Загрузите архив на сервер и выполните:
#     unzip -o socnet-vX.zip && bash socnet/deploy/update.sh
# Перед обновлением делается резервная копия. Данные и настройки не трогаются.
set -euo pipefail
[ -f /etc/cron.daily/socnet-backup ] && /etc/cron.daily/socnet-backup
exec bash "$(dirname "$0")/install.sh"
