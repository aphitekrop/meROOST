package org.meroost.app;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.util.Base64;
import android.webkit.CookieManager;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

@CapacitorPlugin(name = "RoostFiles")
public class RoostFilesPlugin extends Plugin {
    private volatile boolean saving = false;

    private boolean authorize(PluginCall call) {
        MainActivity activity = (MainActivity) getActivity();
        if (!activity.trusted(getBridge().getWebView().getUrl())) {
            call.reject("Сохранение доступно только на сервере Roost");
            return false;
        }
        return true;
    }

    @PluginMethod
    public void save(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!authorize(call)) return;
            String data = call.getString("data", "");
            if (data.length() > ((25 * 1024 * 1024 + 2) / 3) * 4) {
                call.reject("Файл больше 25 МБ");
                return;
            }
            chooseFile(call);
        });
    }

    @PluginMethod
    public void download(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!authorize(call)) return;
            if (!OriginPolicy.mediaUrl(call.getString("url"), getBridge().getConfig().getServerUrl())) {
                call.reject("Этот файл скачайте через браузер");
                return;
            }
            chooseFile(call);
        });
    }

    private void chooseFile(PluginCall call) {
        if (saving) {
            call.reject("Дождитесь сохранения предыдущего файла");
            return;
        }
        saving = true;
        String filename = call.getString("filename", "roost-file").replaceAll("[\\\\/\\p{Cntrl}]", "_");
        if (filename.length() > 160) filename = filename.substring(0, 160);
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType(call.getString("mime", "application/octet-stream"));
        intent.putExtra(Intent.EXTRA_TITLE, filename);
        try {
            startActivityForResult(call, intent, "selectedFile");
        } catch (Exception error) {
            saving = false;
            call.reject("Не удалось открыть выбор файла");
        }
    }

    @ActivityCallback
    private void selectedFile(PluginCall call, ActivityResult result) {
        if (call == null) { saving = false; return; }
        if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null || result.getData().getData() == null) {
            saving = false;
            call.reject("Отменено");
            return;
        }
        Uri destination = result.getData().getData();
        getBridge().execute(() -> {
            try {
                try (OutputStream output = getContext().getContentResolver().openOutputStream(destination, "w")) {
                if (output == null) throw new java.io.IOException("No output");
                String url = call.getString("url");
                if (url == null) {
                    output.write(Base64.decode(call.getString("data", ""), Base64.DEFAULT));
                } else {
                    // Validate again: save() must not become a bypass for download().
                    if (!OriginPolicy.mediaUrl(url, getBridge().getConfig().getServerUrl())) {
                        throw new java.io.IOException("Untrusted URL");
                    }
                    HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
                    try {
                        connection.setInstanceFollowRedirects(false);
                        connection.setConnectTimeout(15000);
                        connection.setReadTimeout(30000);
                        String cookie = CookieManager.getInstance().getCookie(url);
                        if (cookie != null) connection.setRequestProperty("Cookie", cookie);
                        if (connection.getResponseCode() != 200) throw new java.io.IOException("HTTP failure");
                        try (InputStream input = connection.getInputStream()) {
                            byte[] buffer = new byte[65536];
                            int read;
                            while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
                        }
                    } finally { connection.disconnect(); }
                }
                }
                call.resolve(new JSObject().put("saved", true));
            } catch (Exception error) {
                try { DocumentsContract.deleteDocument(getContext().getContentResolver(), destination); } catch (Exception ignored) { }
                call.reject("Не удалось сохранить файл. Проверьте доступ, интернет и свободное место.");
            } finally { saving = false; }
        });
    }
}
