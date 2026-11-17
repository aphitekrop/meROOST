import { Capacitor, registerPlugin } from "@capacitor/core";

export const isAndroidApp = () => Capacitor.isNativePlatform() && Capacitor.getPlatform() === "android";
const files = registerPlugin("RoostFiles");

// В Android системный диалог выбирает место сохранения. Доступ ко всем файлам не нужен.
export function enableNativeDownloads() {
  if (!isAndroidApp()) return;
  document.addEventListener("click", async (event) => {
    const link = event.target.closest?.("a[download]");
    if (!link || event.defaultPrevented) return;
    const url = new URL(link.href, location.href);
    if (url.protocol !== "blob:" && url.origin !== location.origin) return;
    event.preventDefault();
    const filename = link.download || decodeURIComponent(url.pathname.split("/").pop()) || "roost-file";
    try {
      if (url.protocol === "blob:") {
        const blob = await fetch(url).then((r) => r.blob());
        if (blob.size > 25 * 1024 * 1024) throw new Error("Файл больше 25 МБ: скачайте его через браузер.");
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(",")[1]);
          reader.onerror = reject;
          reader.readAsDataURL(blob);
        });
        await files.save({ data, filename, mime: blob.type || "application/octet-stream" });
      } else {
        await files.download({ url: url.href, filename });
      }
    } catch (error) {
      if (error.message !== "Отменено") window.alert(error.message || "Не удалось сохранить файл");
    }
  });
}
