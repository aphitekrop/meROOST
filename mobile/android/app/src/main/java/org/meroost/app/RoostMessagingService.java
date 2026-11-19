package org.meroost.app;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

public class RoostMessagingService extends FirebaseMessagingService {
    static volatile boolean foreground;
    static String safePath(String path) {
        return PushPolicy.path(path);
    }
    @Override public void onNewToken(String token) {
        getSharedPreferences("roost_push", 0).edit().putString("token", token).apply();
    }
    @Override public void onMessageReceived(RemoteMessage message) {
        SharedPreferences prefs = getSharedPreferences("roost_push", 0);
        String binding = message.getData().get("binding");
        boolean test = "test".equals(message.getData().get("kind"));
        if (!PushPolicy.display(prefs.getBoolean("enabled", false), prefs.getString("binding", ""), binding, foreground, test)) return;
        if (!NotificationManagerCompat.from(this).areNotificationsEnabled()) return;
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(new NotificationChannel("roost_events", "Сообщения и события Roost", NotificationManager.IMPORTANCE_DEFAULT));
        int id = (int) (System.currentTimeMillis() & 0x7fffffff);
        Intent intent = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra("roost_path", safePath(message.getData().get("url"))).putExtra("roost_binding", binding);
        PendingIntent open = PendingIntent.getActivity(this, id, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String body = "update".equals(message.getData().get("kind")) ? "Roost обновлён. Откройте приложение." : "Новое уведомление в Roost";
        boolean preview = "1".equals(message.getData().get("preview")) && !"update".equals(message.getData().get("kind"));
        String title = preview ? PushPolicy.notificationText(message.getData().get("title"), "Roost.beta", 80) : "Roost.beta";
        if (preview) body = PushPolicy.notificationText(message.getData().get("body"), body, 240);
        android.app.Notification publicVersion = new NotificationCompat.Builder(this, "roost_events")
            .setSmallIcon(org.meroost.app.R.drawable.ic_push).setContentTitle("Roost.beta")
            .setContentText("Новое уведомление в Roost").setVisibility(NotificationCompat.VISIBILITY_PUBLIC).build();
        NotificationCompat.Builder notification = new NotificationCompat.Builder(this, "roost_events")
            .setSmallIcon(org.meroost.app.R.drawable.ic_push)
            .setContentTitle(title).setContentText(body).setStyle(new NotificationCompat.BigTextStyle().bigText(body))
            .setSubText("update".equals(message.getData().get("kind")) ? "Обновление Roost" : PushPolicy.eventLabel(message.getData().get("event")))
            .setPublicVersion(publicVersion).setContentIntent(open).setAutoCancel(true)
            .setOnlyAlertOnce(true).setVisibility(NotificationCompat.VISIBILITY_PRIVATE);
        if (preview) notification.setLargeIcon(PushAvatar.initials(title));
        try {
            manager.notify(id, notification.build());
            // Show immediately, then replace initials without a second sound/vibration.
            android.graphics.Bitmap avatar = preview ? PushAvatar.load(this, message.getData().get("avatar")) : null;
            if (avatar != null && PushPolicy.display(prefs.getBoolean("enabled", false), prefs.getString("binding", ""), binding, foreground, test)) {
                manager.notify(id, notification.setLargeIcon(avatar).build());
            }
        } catch (SecurityException ignored) { }
    }
}
