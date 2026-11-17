package org.meroost.app;

import android.Manifest;
import android.app.NotificationManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import androidx.core.app.NotificationManagerCompat;
import com.getcapacitor.*;
import com.getcapacitor.annotation.*;
import com.google.firebase.messaging.FirebaseMessaging;
import java.util.UUID;

@CapacitorPlugin(name = "RoostPush", permissions = {
    @Permission(alias = "notifications", strings = {Manifest.permission.POST_NOTIFICATIONS})
})
public class RoostPushPlugin extends Plugin {
    private static com.google.android.gms.tasks.Task<Void> deletion;
    private SharedPreferences prefs() { return getContext().getSharedPreferences("roost_push", 0); }
    private boolean trusted(PluginCall call) {
        if (!((MainActivity) getActivity()).trusted(getBridge().getWebView().getUrl())) {
            call.reject("Push доступны только в Roost"); return false;
        }
        return true;
    }
    @PluginMethod public void status(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!trusted(call)) return;
            call.resolve(new JSObject().put("enabled", prefs().getBoolean("enabled", false)
                && NotificationManagerCompat.from(getContext()).areNotificationsEnabled())
                .put("token", prefs().getString("token", "")).put("binding", prefs().getString("binding", "")));
        });
    }
    @PluginMethod public void prepare(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!trusted(call)) return;
            call.getData().put("_epoch", prefs().getLong("epoch", 0));
            if (Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED) {
                requestPermissionForAlias("notifications", call, "permissionResult");
            } else register(call);
        });
    }
    @PermissionCallback private void permissionResult(PluginCall call) { register(call); }
    private void register(PluginCall call) {
        if (call.getData().optLong("_epoch", -1) != prefs().getLong("epoch", 0)) { call.reject("Подписка отменена"); return; }
        if (deletion != null && !deletion.isComplete()) { deletion.addOnCompleteListener(result -> register(call)); return; }
        if (!NotificationManagerCompat.from(getContext()).areNotificationsEnabled()) { call.reject("Разрешите уведомления в настройках Android"); return; }
        String binding = prefs().getString("binding", "");
        if (binding.isEmpty()) binding = UUID.randomUUID().toString().replace("-", "");
        final String current = binding;
        prefs().edit().putString("binding", current).apply();
        FirebaseMessaging.getInstance().setAutoInitEnabled(true);
        FirebaseMessaging.getInstance().getToken().addOnCompleteListener(task -> {
            if (!current.equals(prefs().getString("binding", ""))) { call.reject("Подписка отменена"); return; }
            if (!task.isSuccessful()) { call.reject("Не удалось подключиться к Firebase. Проверьте Google Play Services и интернет."); return; }
            prefs().edit().putString("token", task.getResult()).apply();
            call.resolve(new JSObject().put("token", task.getResult()).put("binding", current));
        });
    }
    @PluginMethod public void commit(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!trusted(call)) return;
            if (!call.getString("binding", "-").equals(prefs().getString("binding", ""))) { call.reject("Подписка устарела"); return; }
            prefs().edit().putBoolean("enabled", true).apply();
            call.resolve();
        });
    }
    @PluginMethod public void disable(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (!trusted(call)) return;
            long epoch = prefs().getLong("epoch", 0) + 1;
            prefs().edit().clear().putLong("epoch", epoch).apply();
            ((NotificationManager) getContext().getSystemService(Context.NOTIFICATION_SERVICE)).cancelAll();
            FirebaseMessaging.getInstance().setAutoInitEnabled(false);
            deletion = FirebaseMessaging.getInstance().deleteToken();
            call.resolve();
        });
    }
}
