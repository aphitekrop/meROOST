package org.meroost.app;

import android.graphics.Color;
import android.os.Build;
import android.view.View;
import android.view.Window;
import androidx.core.graphics.ColorUtils;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;

/** Android owns the safe frame; WebView receives zero remaining system/IME insets. */
final class SystemChrome {
    private final Window window;
    private int color = Color.rgb(16, 26, 39);

    SystemChrome(Window window) {
        this.window = window;
        WindowCompat.setDecorFitsSystemWindows(window, false);
        View decor = window.getDecorView();
        ViewCompat.setOnApplyWindowInsetsListener(decor, (view, insets) -> {
            Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            Insets ime = insets.getInsets(WindowInsetsCompat.Type.ime());
            view.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, ime.bottom));
            return new WindowInsetsCompat.Builder(insets)
                .setInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout(), Insets.NONE)
                .setInsets(WindowInsetsCompat.Type.ime(), Insets.NONE)
                .setDisplayCutout(null)
                .setVisible(WindowInsetsCompat.Type.ime(), false).build();
        });
        restore();
    }

    void setColor(String value) {
        if (value != null && value.matches("#[0-9a-fA-F]{6}")) {
            color = Color.parseColor(value);
            restore();
        }
    }

    @SuppressWarnings("deprecation")
    void restore() {
        View decor = window.getDecorView();
        // A painted native safe area also works on Android 15/16, where bar colors are transparent.
        boolean light = ColorUtils.calculateContrast(Color.BLACK, color) > ColorUtils.calculateContrast(Color.WHITE, color);
        decor.setBackgroundColor(color);
        window.setStatusBarColor(Color.TRANSPARENT);
        // Android 7 cannot draw dark navigation icons, so retain a contrasting bottom bar.
        window.setNavigationBarColor(Build.VERSION.SDK_INT < 26 && light ? Color.rgb(16, 26, 39) : Color.TRANSPARENT);
        if (Build.VERSION.SDK_INT >= 29) {
            window.setStatusBarContrastEnforced(false);
            window.setNavigationBarContrastEnforced(false);
        }
        WindowCompat.getInsetsController(window, decor).setAppearanceLightStatusBars(light);
        WindowCompat.getInsetsController(window, decor).setAppearanceLightNavigationBars(light);
        ViewCompat.requestApplyInsets(decor);
    }
}
