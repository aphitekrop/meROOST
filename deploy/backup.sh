#!/usr/bin/env bash
# Ежедневная резервная копия: база + фото и видео. Хранятся последние 7 дней.
# Файлы копируются «жёсткими ссылками»: одинаковый файл в семи копиях занимает
# место один раз, поэтому видео не съедают диск.
# Сообщения и анкеты в копии зашифрованы — ключ DATA_KEYS храните отдельно.
set -euo pipefail
DATA=/opt/socnet/data
DIR=/opt/socnet/backups
STAMP=$(date +%Y-%m-%d_%H%M)
TMP=$(mktemp -d)

# .backup делает согласованную копию, даже если сервер в этот момент пишет в базу
sqlite3 "$DATA/socnet.db" ".backup '$TMP/socnet.db'"
tar -czf "$DIR/socnet-$STAMP.tar.gz" -C "$TMP" socnet.db
rm -rf "$TMP"
mkdir -p "$DIR/files-$STAMP"
for d in uploads archive; do
  if [ -d "$DATA/$d" ]; then cp -al "$DATA/$d" "$DIR/files-$STAMP/$d"; fi
done
chown -R socnet:socnet "$DIR/files-$STAMP"
chmod 700 "$DIR/files-$STAMP"
chown socnet:socnet "$DIR/socnet-$STAMP.tar.gz"
chmod 600 "$DIR/socnet-$STAMP.tar.gz"

ls -1t "$DIR"/socnet-*.tar.gz | tail -n +8 | xargs -r rm --
ls -1dt "$DIR"/files-* 2>/dev/null | tail -n +8 | xargs -r rm -rf --
echo "Копия: $DIR/socnet-$STAMP.tar.gz"
