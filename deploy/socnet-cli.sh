#!/usr/bin/env bash
# Команда «socnet» на сервере.
set -euo pipefail
APP=/opt/socnet/app/backend
ENV_FILE=/opt/socnet/data/socnet.env

run_cli() {
  cd "$APP"
  sudo -u socnet bash -c "set -a; . '$ENV_FILE'; set +a; exec .venv/bin/python -m app.cli $*"
}

case "${1:-help}" in
  make-admin|make-moderator|make-user|unban)
    [ -n "${2:-}" ] || { echo "Укажите имя: socnet $1 ИМЯ"; exit 1; }
    run_cli "$1" "$(printf %q "$2")" ;;
  reencrypt) run_cli reencrypt ;;
  test-email)
    [ -n "${2:-}" ] || { echo "Укажите адрес: socnet test-email you@gmail.com"; exit 1; }
    run_cli test-email "$(printf %q "$2")" ;;
  relay-secret)
    echo "Секрет для мостика (вставьте его в скрипт и в EMAIL_RELAY_SECRET):"
    python3 -c 'import secrets; print(secrets.token_urlsafe(24))' ;;
  logs) journalctl -u socnet -n "${2:-100}" --no-pager ;;
  follow) journalctl -u socnet -f ;;
  codes) journalctl -u socnet --since "1 hour ago" --no-pager | grep -A6 "ПИСЬМО" || echo "Писем за последний час нет" ;;
  restart) systemctl restart socnet && echo "Перезапущено" ;;
  status) systemctl status socnet --no-pager; curl -fsS http://127.0.0.1:8000/health; echo ;;
  backup) /etc/cron.daily/socnet-backup ;;
  config) nano "$ENV_FILE" && systemctl restart socnet && echo "Настройки применены" ;;
  ssh-lock)
    # Запретить вход по паролю — только по SSH-ключу
    if ! grep -qE '^(ssh-|ecdsa-|sk-)' /root/.ssh/authorized_keys 2>/dev/null; then
      echo "На сервере нет ни одного SSH-ключа. Сначала добавьте ключ (см. инструкцию), иначе вы потеряете доступ."
      exit 1
    fi
    cat > /etc/ssh/sshd_config.d/00-socnet.conf <<'CONF'
# socnet: вход только по ключу (отменить: socnet ssh-unlock)
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
CONF
    sshd -t && { systemctl reload ssh 2>/dev/null || systemctl reload sshd; }
    echo "Готово: вход по паролю выключен."
    echo "НЕ закрывайте это окно, пока не проверите в НОВОМ окне, что ssh root@IP пускает без пароля."
    ;;
  ssh-unlock)
    rm -f /etc/ssh/sshd_config.d/00-socnet.conf
    sshd -t && { systemctl reload ssh 2>/dev/null || systemctl reload sshd; }
    echo "Вход по паролю снова разрешён." ;;
  domain)
    NEW=$(echo "${2:-}" | sed -E 's#^https?://##; s#/.*$##' | tr 'A-Z' 'a-z')
    [ -n "$NEW" ] || { echo "Укажите домен: socnet domain example.com"; exit 1; }
    MY_IP=$(curl -4 -fsS --max-time 10 https://api.ipify.org || true)
    DNS_IP=$(getent ahostsv4 "$NEW" | awk 'NR==1{print $1}')
    if [ "$DNS_IP" != "$MY_IP" ]; then
      echo "Домен $NEW сейчас указывает на «${DNS_IP:-никуда}», а адрес этого сервера — $MY_IP."
      echo "Добавьте у регистратора A-запись: $NEW → $MY_IP, подождите 10–60 минут и повторите."
      exit 1
    fi
    sed -i "s|^SITE_ADDRESS=.*|SITE_ADDRESS=$NEW|; s|^SITE_URL=.*|SITE_URL=https://$NEW|" "$ENV_FILE"
    sed "s|{SITE}|$NEW|g" /opt/socnet/app/deploy/Caddyfile > /etc/caddy/Caddyfile
    systemctl reload caddy && systemctl restart socnet
    echo "Готово: https://$NEW (первое открытие — до минуты, пока выдаётся сертификат)"
    ;;
  *)
    cat <<EOF
Команды:
  socnet make-admin ИМЯ      сделать администратором
  socnet make-moderator ИМЯ  сделать модератором
  socnet unban ИМЯ           снять блокировку
  socnet logs [N]            последние N строк журнала
  socnet follow              журнал в реальном времени (выход: Ctrl+C)
  socnet codes               коды из писем за последний час (пока не настроена почта)
  socnet test-email АДРЕС     проверить отправку почты и понять, что не так
  socnet relay-secret        секрет для почтового мостика (deploy/gmail-relay.gs)
  socnet config              изменить настройки (почта, Google…) и перезапустить
  socnet domain ДОМЕН        перевести сайт на свой домен
  socnet ssh-lock            запретить вход по паролю (только SSH-ключ)
  socnet ssh-unlock          снова разрешить вход по паролю
  socnet restart | status | backup
EOF
    ;;
esac
