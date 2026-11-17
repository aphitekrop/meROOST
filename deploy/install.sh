#!/usr/bin/env bash
# Установка соцсети на чистый сервер Ubuntu 22.04/24.04. Запуск от root:
#     bash socnet/deploy/install.sh
# Повторный запуск безопасен: секреты и данные не перезаписываются,
# код и сайт обновляются (так же работает deploy/update.sh).
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"   # распакованный проект
APP=/opt/socnet/app                         # код (заменяется при обновлении)
DATA=/opt/socnet/data                       # база, фото, настройки — НЕ трогаем
BACKUPS=/opt/socnet/backups
ENV_FILE=$DATA/socnet.env

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }

[ "$(id -u)" = 0 ] || { echo "Запустите от root"; exit 1; }

# ---------- 1. Адрес сайта ----------
if [ -f "$ENV_FILE" ]; then
  SITE=$(grep -E '^SITE_ADDRESS=' "$ENV_FILE" | cut -d= -f2-)
  say "Обновление существующей установки: https://$SITE"
else
  IP=$(curl -4 -fsS --max-time 10 https://api.ipify.org || hostname -I | awk '{print $1}')
  DEFAULT_SITE="$(echo "$IP" | tr . -).sslip.io"
  echo
  echo "Адрес сайта. Если своего домена пока нет — просто нажмите Enter:"
  echo "будет бесплатный адрес $DEFAULT_SITE (работает сразу, с HTTPS)."
  read -rp "Адрес [$DEFAULT_SITE]: " SITE
  SITE=${SITE:-$DEFAULT_SITE}
  SITE=${SITE#https://}; SITE=${SITE#http://}; SITE=${SITE%%/*}
fi

# ---------- 2. Системные пакеты ----------
say "Устанавливаю системные пакеты (несколько минут)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip sqlite3 unzip curl ufw gnupg ffmpeg >/dev/null
if ! apt-get install -y -qq caddy >/dev/null 2>&1; then
  # В старых Ubuntu Caddy нет в стандартных пакетах — берём из официального репозитория
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
fi
if ! command -v node >/dev/null || [ "$(node -v | cut -d. -f1 | tr -d v)" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null
  apt-get install -y -qq nodejs >/dev/null
fi

# На маленьком сервере сборке сайта не хватает памяти — добавляем «файл подкачки»
if [ "$(free -m | awk '/Swap/{print $2}')" -lt 512 ] && [ ! -f /swapfile ]; then
  say "Добавляю 1 ГБ подкачки"
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# ---------- 3. Пользователь и папки ----------
id socnet >/dev/null 2>&1 || useradd --system --home /opt/socnet --shell /usr/sbin/nologin socnet
mkdir -p "$APP" "$DATA/uploads" "$BACKUPS"

say "Копирую код"
rm -rf "$APP.new" && mkdir -p "$APP.new"
cp -r "$SRC/backend" "$SRC/frontend" "$SRC/deploy" "$APP.new/"
rm -rf "$APP.new/backend/.venv" "$APP.new/frontend/node_modules" "$APP.new/backend/.env" "$APP.new/backend/"*.db
# Окружение Python и пакеты сайта переносим со старой версии — быстрее
[ -d "$APP/backend/.venv" ] && mv "$APP/backend/.venv" "$APP.new/backend/.venv"
[ -d "$APP/frontend/node_modules" ] && mv "$APP/frontend/node_modules" "$APP.new/frontend/node_modules"
rm -rf "$APP" && mv "$APP.new" "$APP"

# ---------- 4. Настройки и секреты (только при первой установке) ----------
if [ ! -f "$ENV_FILE" ]; then
  say "Создаю настройки и секретные ключи"
  JWT=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
  KEY=$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')
  cat > "$ENV_FILE" <<EOF
# Настройки соцсети на сервере. После правки: systemctl restart socnet
SITE_ADDRESS=$SITE
SITE_URL=https://$SITE
DEV_MODE=false
DATABASE_URL=sqlite+aiosqlite:///$DATA/socnet.db
MEDIA_DIR=$DATA/uploads
JWT_SECRET=$JWT
# КЛЮЧ ШИФРОВАНИЯ. Сохраните копию у себя (не на этом сервере)!
# Без него сообщения и анкеты из резервных копий не прочитать.
DATA_KEYS=$KEY

# Почта для кодов подтверждения. Пример для Яндекса (нужен «пароль приложения»):
# SMTP_HOST=smtp.yandex.ru
# SMTP_PORT=465
# SMTP_SSL=true
# SMTP_USER=you@yandex.ru
# SMTP_PASSWORD=пароль-приложения
# SMTP_FROM=you@yandex.ru

# Если хостинг закрыл почтовые порты — «мостик» через Google (инструкция: deploy/gmail-relay.gs)
# EMAIL_RELAY_URL=https://script.google.com/macros/s/.../exec
# EMAIL_RELAY_SECRET=

# Вход через Google (необязательно)
# GOOGLE_CLIENT_ID=
# Проверка «не робот» Cloudflare Turnstile (необязательно)
# TURNSTILE_SITE_KEY=
# TURNSTILE_SECRET=
EOF
  FIRST_INSTALL=1
fi
# Старые установки: дописываем заготовки настроек, появившихся в новых версиях
if ! grep -q "EMAIL_RELAY" "$ENV_FILE"; then
  cat >> "$ENV_FILE" <<'ENVEOF'

# Если хостинг закрыл почтовые порты — «мостик» через Google (инструкция: deploy/gmail-relay.gs)
# EMAIL_RELAY_URL=https://script.google.com/macros/s/.../exec
# EMAIL_RELAY_SECRET=
ENVEOF
fi
if ! grep -q "KLIPY_API_KEY" "$ENV_FILE"; then
  printf '\n# GIF в сообщениях и комментариях: ключ с klipy.com (Developers → Create API Key)\n# KLIPY_API_KEY=\n' >> "$ENV_FILE"
fi
if ! grep -q "^SITE_NAME=" "$ENV_FILE"; then
  printf '\n# Название сети (в письмах и уведомлениях)\nSITE_NAME=Roost\n' >> "$ENV_FILE"
fi
chmod 600 "$ENV_FILE"
chown -R socnet:socnet /opt/socnet
# Caddy отдаёт фото и видео напрямую (быстрее и с перемоткой видео):
# ему можно заходить в data/ (но не читать список файлов) и читать uploads/
chmod 711 "$DATA"
chmod 755 "$DATA/uploads"

# ---------- 5. Бэкенд ----------
say "Устанавливаю бэкенд (Python)"
sudo -u socnet python3 -m venv "$APP/backend/.venv"
sudo -u socnet "$APP/backend/.venv/bin/pip" install -q --upgrade pip
sudo -u socnet "$APP/backend/.venv/bin/pip" install -q -r "$APP/backend/requirements.txt"

# ---------- 6. Сайт ----------
say "Собираю сайт (1–3 минуты)"
cd "$APP/frontend"
sudo -u socnet HOME=/opt/socnet npm install --no-audit --no-fund --loglevel=error
sudo -u socnet HOME=/opt/socnet npm run build --silent

# ---------- 7. Службы ----------
say "Настраиваю автозапуск, HTTPS и резервные копии"
install -m 644 "$APP/deploy/socnet.service" /etc/systemd/system/socnet.service
sed "s|{SITE}|$SITE|g" "$APP/deploy/Caddyfile" > /etc/caddy/Caddyfile
install -m 755 "$APP/deploy/backup.sh" /etc/cron.daily/socnet-backup
install -m 755 "$APP/deploy/socnet-cli.sh" /usr/local/bin/socnet

systemctl daemon-reload
systemctl enable --now socnet >/dev/null 2>&1
systemctl restart socnet
systemctl reload caddy 2>/dev/null || systemctl restart caddy

# Брандмауэр: снаружи открыты только SSH и сайт
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

# ---------- 8. Проверка ----------
say "Проверяю, что всё запустилось"
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
  sleep 1
done
if curl -fsS http://127.0.0.1:8000/health; then
  echo
else
  warn "Бэкенд не ответил. Посмотрите ошибку: journalctl -u socnet -n 50"
  exit 1
fi

echo
printf '\033[1;32mГотово! Сайт: https://%s\033[0m\n' "$SITE"
echo "Первое открытие может занять до минуты — сервер получает HTTPS-сертификат."
echo
echo "Полезные команды:"
echo "  socnet make-admin ИМЯ    — сделать себя администратором (после регистрации)"
echo "  socnet logs              — журнал сервера (там же коды из писем, пока нет почты)"
echo "  socnet restart           — перезапустить"
echo "  socnet backup            — сделать резервную копию сейчас"
if [ "${FIRST_INSTALL:-0}" = 1 ]; then
  echo
  warn "ВАЖНО: сохраните у себя (в менеджер паролей) ключ шифрования:"
  grep '^DATA_KEYS=' "$ENV_FILE"
  warn "Без него зашифрованные сообщения из резервных копий не восстановить."
fi
