package org.meroost.app;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.BitmapShader;
import android.graphics.Shader;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/** Public profile avatars only. Never sends session cookies or follows redirects. */
final class PushAvatar {
    private PushAvatar() { }
    static Bitmap initials(String title) {
        Bitmap result = Bitmap.createBitmap(128, 128, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(result);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(Color.rgb(86, 73, 157));
        canvas.drawCircle(64, 64, 64, paint);
        String label = title == null ? "R" : title.trim();
        String letter = label.isEmpty() ? "R" : label.substring(0, label.offsetByCodePoints(0, 1)).toUpperCase(Locale.ROOT);
        paint.setColor(Color.WHITE); paint.setTextSize(52); paint.setTextAlign(Paint.Align.CENTER);
        canvas.drawText(letter, 64, 64 - (paint.ascent() + paint.descent()) / 2, paint);
        return result;
    }
    private static byte[] read(InputStream stream, int limit) throws java.io.IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        int count;
        while ((count = stream.read(buffer)) != -1) {
            if (out.size() + count > limit) throw new java.io.IOException("Image exceeds notification limit");
            out.write(buffer, 0, count);
        }
        return out.toByteArray();
    }
    static Bitmap load(Context context, String path) {
        if (!PushPolicy.avatarPath(path)) return null;
        HttpURLConnection connection = null;
        try {
            String origin;
            try (InputStream config = context.getAssets().open("capacitor.config.json")) {
                origin = new JSONObject(new String(read(config, 32768), StandardCharsets.UTF_8)).getJSONObject("server").getString("url");
            }
            if (!OriginPolicy.trusted(origin, origin)) return null;
            URL url = new URL(new URL(origin), path);
            if (!OriginPolicy.mediaUrl(url.toString(), origin)) return null;
            connection = (HttpURLConnection) url.openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(2000); connection.setReadTimeout(2000);
            connection.setUseCaches(false); connection.setRequestProperty("Cookie", "");
            connection.setRequestProperty("Accept", "image/webp");
            if (connection.getResponseCode() != 200) return null;
            byte[] bytes;
            try (InputStream input = connection.getInputStream()) { bytes = read(input, 512 * 1024); }
            BitmapFactory.Options bounds = new BitmapFactory.Options(); bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(bytes, 0, bytes.length, bounds);
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0 || bounds.outWidth > 1024 || bounds.outHeight > 1024) return null;
            Bitmap decoded = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
            if (decoded == null) return null;
            Bitmap scaled = Bitmap.createScaledBitmap(decoded, 128, 128, true);
            Bitmap circle = Bitmap.createBitmap(128, 128, Bitmap.Config.ARGB_8888);
            Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
            paint.setShader(new BitmapShader(scaled, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP));
            new Canvas(circle).drawCircle(64, 64, 64, paint);
            return circle;
        } catch (Exception ignored) { return null; }
        finally { if (connection != null) connection.disconnect(); }
    }
}
