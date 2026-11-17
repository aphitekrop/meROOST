package org.meroost.app;

import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "RoostChrome")
public class RoostChromePlugin extends Plugin {
    @PluginMethod public void setTheme(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            MainActivity activity = (MainActivity) getActivity();
            String color = call.getString("color", "");
            if (!activity.trusted(getBridge().getWebView().getUrl()) || !color.matches("#[0-9a-fA-F]{6}")) {
                call.reject("Недопустимый цвет или адрес страницы");
                return;
            }
            activity.setChromeColor(color);
            call.resolve();
        });
    }
}
