# Включение новых уведомлений на сервере Roost

Нужны обе части: обновлённый сайт/backend и APK 9. Устанавливать APK 8 перед APK 9 не требуется. База, `/opt/socnet/data/socnet.env` и `/etc/roost` остаются на месте.

1. Скачайте новый `downloads/roost-0.3.zip` из GitHub кнопкой **Download raw**. Сохраните его в «Загрузки» под именем `roost-0.3.zip`.
2. На компьютере в PowerShell выполните:

```powershell
scp "$env:USERPROFILE\Downloads\roost-0.3.zip" root@31.59.170.90:/root/roost-push9.zip
```

3. В SSH **нового сервера** (`root@server-p855`) выполните блок целиком. В конце сервис ненадолго перезапускается; Caddy и его конфигурация не меняются.

```bash
sudo bash <<'SH'
set -euo pipefail
apt-get install -y unzip rsync
mkdir -p /root/roost-push9-files
unzip -q -o /root/roost-push9.zip -d /root/roost-push9-files
src=/root/roost-push9-files/roost
test -f "$src/backend/app/main.py"
test -f "$src/frontend/dist/index.html"
python3 -c "import json; from pathlib import Path; assert json.loads(Path('/root/roost-push9-files/roost/frontend/dist/android/apk.json').read_text())['versionCode'] == 9, 'Нужен архив с APK 9'"
/etc/cron.daily/socnet-backup
systemctl stop socnet
rsync -a --exclude='.venv/' --exclude='.env' --exclude='*.db' --exclude='uploads/' --exclude='__pycache__/' "$src/backend/" /opt/socnet/app/backend/
rsync -a --delete "$src/frontend/dist/" /opt/socnet/app/frontend/dist/
chown -R socnet:socnet /opt/socnet/app/backend /opt/socnet/app/frontend/dist
chmod 755 /opt/socnet /opt/socnet/app /opt/socnet/app/frontend /opt/socnet/app/frontend/dist
systemctl start socnet
curl --fail --silent --show-error --retry 10 --retry-connrefused --retry-delay 2 --max-time 10 http://127.0.0.1:8000/health
SH
```

При ошибке остановитесь и сохраните её текст. Если ошибка появилась после остановки socnet, проверьте `sudo systemctl status socnet --no-pager -l` и `sudo journalctl -u socnet -n 30 --no-pager`. Не меняйте базу и ключи Firebase для исправления ошибки установки.

4. На телефоне откройте **https://meroost.duckdns.org/android/roost-beta.apk** и установите обновление поверх Roost.beta. Удалять прежнее приложение не нужно: подпись APK 9 совпадает с предыдущими сборками.
5. Войдите в прежний аккаунт. В «Настройки → Уведомления» проверьте «Получать уведомления» и «Показывать текст сообщения». Сверните приложение. Отправьте сообщение и оставьте комментарий со второго аккаунта с аватаркой; проверьте разные подписи, текст, аватар и открытие нужной страницы по нажатию. Затем выключите показ текста и повторите: имя, содержимое и аватар должны исчезнуть. Чаты без звука не должны присылать push.

Кнопка тестового уведомления показывает нейтральный тест, а не реальный комментарий с аватаром. Если через VPN push пропадает, сравните доставку без него: серверный ответ FCM 200 не гарантирует получение телефоном.
