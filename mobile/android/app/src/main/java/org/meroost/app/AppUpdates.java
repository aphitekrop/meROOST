package org.meroost.app;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Checks only while the app is open. No push service or background tracking. */
final class AppUpdates {
    private final MainActivity activity;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final SharedPreferences preferences;
    private boolean active;
    private boolean checking;
    private int offeredApk;
    private AlertDialog dialog;
    private final Runnable poll = this::check;

    AppUpdates(MainActivity activity) {
        this.activity = activity;
        preferences = activity.getSharedPreferences("roost_updates", 0);
    }

    void start() {
        active = true;
        handler.removeCallbacks(poll);
        check();
    }

    void stop() {
        active = false;
        handler.removeCallbacks(poll);
    }

    void destroy() {
        stop();
        if (dialog != null) dialog.dismiss();
        network.shutdownNow();
    }

    private void check() {
        if (!active || checking) return;
        checking = true;
        String server = activity.getBridge().getConfig().getServerUrl();
        network.execute(() -> {
            JSONObject update = null;
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(server + "/android/update.json").openConnection();
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(5000);
                connection.setReadTimeout(5000);
                connection.setUseCaches(false);
                connection.setRequestProperty("Cache-Control", "no-cache");
                connection.setRequestProperty("Accept", "application/json");
                if (connection.getResponseCode() == 200) {
                    try (InputStream input = connection.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                        byte[] bytes = new byte[4096];
                        int count;
                        while ((count = input.read(bytes)) != -1) {
                            if (output.size() + count > 65536) throw new java.io.IOException("Oversized manifest");
                            output.write(bytes, 0, count);
                        }
                        update = new JSONObject(output.toString(StandardCharsets.UTF_8.name()));
                    }
                }
            } catch (Exception ignored) {
                // Offline, an old server or a temporary failure is not an update notification.
            } finally {
                if (connection != null) connection.disconnect();
            }
            JSONObject result = update;
            handler.post(() -> {
                checking = false;
                if (!active || activity.isFinishing() || activity.isDestroyed()) return;
                if (result != null) offer(result, server);
                handler.removeCallbacks(poll);
                handler.postDelayed(poll, 60000);
            });
        });
    }

    private void offer(JSONObject update, String server) {
        if (dialog != null && dialog.isShowing()) return;
        if (update.optInt("schema") != 1) return;
        String build = update.optString("webBuild");
        if (!build.matches("[A-Za-z0-9._-]{1,160}")) return;
        try {
            String seen = preferences.getString("web_build", null);
            int installed = (int) androidx.core.content.pm.PackageInfoCompat.getLongVersionCode(activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0));
            JSONObject apk = update.optJSONObject("android");
            int latest = apk == null ? 0 : apk.optInt("versionCode", 0);
            String path = apk == null ? "" : apk.optString("apk");
            boolean samePackage = apk != null && activity.getPackageName().equals(apk.optString("package"))
                && "/android/roost-beta.apk".equals(path) && apk.optString("sha256").matches("[a-f0-9]{64}");
            UpdatePolicy.Decision decision = UpdatePolicy.decide(seen, build, installed, latest, samePackage, offeredApk == latest);
            if (decision == UpdatePolicy.Decision.NONE) {
                preferences.edit().putString("web_build", build).apply();
                return;
            }
            if (decision == UpdatePolicy.Decision.APK) {
                offeredApk = latest;
                dialog = new AlertDialog.Builder(activity)
                    .setTitle("Обновление Roost.beta")
                    .setMessage("Доступна новая версия Android-приложения. Скачайте APK и подтвердите обновление в Android. Аккаунт остаётся прежним.")
                    .setPositiveButton("Скачать APK", (d, which) -> {
                        try { activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(server + path))); }
                        catch (android.content.ActivityNotFoundException ignored) { }
                    })
                    .setNegativeButton("Позже", null).create();
            } else {
                dialog = new AlertDialog.Builder(activity)
                    .setTitle("Roost обновлён")
                    .setMessage("На сервере обновилась версия Roost. Перезагрузить интерфейс? Несохранённый ввод может потеряться. Переустанавливать APK не нужно.")
                    .setPositiveButton("Обновить", (d, which) -> activity.getBridge().getWebView().reload())
                    .setNegativeButton("Позже", null).create();
            }
            preferences.edit().putString("web_build", build).apply();
            dialog.show();
        } catch (Exception ignored) { }
    }
}
