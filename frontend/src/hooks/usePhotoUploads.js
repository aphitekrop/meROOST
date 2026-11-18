// Прикрепление фото: файлы загружаются сразу после выбора, пока человек
// пишет текст. Используется в поле нового поста и в поле сообщения.
// Перед загрузкой каждое фото открывается в редакторе (можно нажать «Без изменений»).
// Второй параметр отключает редактор: usePhotoUploads(10, null).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { EDIT_POST, openPhotoEditor } from "../components/PhotoEditor.jsx";

const MAX_FILE_MB = 10;
let nextKey = 1;

export function usePhotoUploads(max = 10, editOpts = EDIT_POST) {
  const [photos, setPhotos] = useState([]); // {key, preview, status: uploading|done|error, media}
  const [error, setError] = useState(null);
  const photosRef = useRef(photos);
  photosRef.current = photos;

  // Освобождаем память превью при уходе со страницы
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.preview)), []);

  const update = (key, patch) =>
    setPhotos((prev) => prev.map((p) => (p.key === key ? { ...p, ...patch } : p)));

  const addFiles = useCallback(
    async (fileList) => {
      setError(null);
      const files = [...fileList].filter((f) => f.type.startsWith("image/"));
      const room = max - photosRef.current.length;
      if (files.length > room) setError(`Можно прикрепить не больше ${max} фото`);
      const queue = files.slice(0, Math.max(0, room));

      for (let i = 0; i < queue.length; i++) {
        let file = queue[i];
        if (editOpts && file.type !== "image/gif" && !/\.gif$/i.test(file.name)) {
          const edited = await openPhotoEditor(file, { ...editOpts, position: [i + 1, queue.length] });
          if (!edited) continue; // человек отменил: это фото не прикрепляем
          file = edited;
        }
        if (file.size > MAX_FILE_MB * 1024 * 1024) {
          setError(`Файл «${file.name}» больше ${MAX_FILE_MB} МБ`);
          continue;
        }
        const item = { key: nextKey++, preview: URL.createObjectURL(file), status: "uploading" };
        setPhotos((prev) => [...prev, item]);
        api
          .uploadMedia(file)
          .then((media) => update(item.key, { status: "done", media }))
          .catch((e) => {
            update(item.key, { status: "error" });
            setError(e.message);
          });
      }
    },
    [max, editOpts]
  );

  const remove = useCallback((key) => {
    setPhotos((prev) => {
      const item = prev.find((p) => p.key === key);
      if (item) URL.revokeObjectURL(item.preview);
      return prev.filter((p) => p.key !== key);
    });
  }, []);

  const clear = useCallback(() => {
    photosRef.current.forEach((p) => URL.revokeObjectURL(p.preview));
    setPhotos([]);
    setError(null);
  }, []);

  const ready = photos.filter((p) => p.status === "done");
  return {
    photos,
    addFiles,
    remove,
    clear,
    error,
    setError,
    uploading: photos.some((p) => p.status === "uploading"),
    mediaIds: ready.map((p) => p.media.id),
    full: photos.length >= max,
  };
}
