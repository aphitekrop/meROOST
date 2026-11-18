package org.meroost.app;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.Configuration;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.PermissionRequest;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebSettings;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import androidx.activity.OnBackPressedCallback;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebChromeClient;
import com.getcapacitor.BridgeWebViewClient;
import java.util.Arrays;

public class MainActivity extends BridgeActivity {
    private AppUpdates updates;
    private SystemChrome chrome;
    private boolean shellReloaded;
    boolean trusted(String url) {
        return OriginPolicy.trusted(url, bridge.getConfig().getServerUrl());
    }

    private void applySystemTextSize() {
        if (bridge == null || bridge.getWebView() == null) return;
        int percent = Math.max(1, Math.round(getResources().getConfiguration().fontScale * 100));
        bridge.getWebView().getSettings().setTextZoom(percent);
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(RoostFilesPlugin.class);
        registerPlugin(RoostChromePlugin.class);
        registerPlugin(RoostPushPlugin.class);
        super.onCreate(savedInstanceState);
        chrome = new SystemChrome(getWindow());
        updates = new AppUpdates(this);
        openPush(getIntent());
        WebView view = bridge.getWebView();
        applySystemTextSize();
        // HTTP cache is disposable; cookies, localStorage and IndexedDB remain intact.
        view.getSettings().setCacheMode(WebSettings.LOAD_NO_CACHE);
        view.clearCache(true);
        view.getSettings().setAllowFileAccess(false);
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            WebViewCompat.addDocumentStartJavaScript(view, ShellRecovery.blockRegistration(),
                java.util.Collections.singleton(bridge.getConfig().getServerUrl()));
        }
        view.getSettings().setJavaScriptCanOpenWindowsAutomatically(false);
        view.setWebViewClient(new BridgeWebViewClient(bridge) {
            @Override
            public void onPageFinished(WebView webView, String url) {
                super.onPageFinished(webView, url);
                if (trusted(url)) webView.evaluateJavascript(ChromeThemeScript.observe(), null);
                if (!trusted(url) || shellReloaded) return;
                shellReloaded = true;
                webView.evaluateJavascript(ShellRecovery.cleanup(), null);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView webView, WebResourceRequest request) {
                Uri url = request.getUrl();
                if (trusted(url.toString())) {
                    if (url.getPath() != null && url.getPath().startsWith("/android/") && url.getPath().endsWith(".apk")) {
                        if (request.hasGesture()) {
                            try { startActivity(new Intent(Intent.ACTION_VIEW, url)); }
                            catch (ActivityNotFoundException ignored) { }
                        }
                        return true;
                    }
                    return false;
                }
                if (url.toString().equals(bridge.getErrorUrl())) return false;
                String scheme = url.getScheme();
                if (request.hasGesture() && ("https".equals(scheme) || "http".equals(scheme)
                    || "mailto".equals(scheme) || "tel".equals(scheme))) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE));
                    } catch (ActivityNotFoundException ignored) { }
                }
                return true;
            }

            @Override
            public void onReceivedHttpError(WebView webView, WebResourceRequest request, WebResourceResponse response) {
                // Серверные HTML-страницы ошибок сохраняют оформление и исходный адрес.
                // Локальная offline-страница нужна только при транспортном сбое.
            }
        });
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (view.canGoBack()) view.goBack();
                else finish();
            }
        });
        view.setWebChromeClient(new BridgeWebChromeClient(bridge) {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                boolean allowed = trusted(request.getOrigin().toString()) && trusted(view.getUrl());
                for (String resource : request.getResources()) {
                    allowed &= Arrays.asList(PermissionRequest.RESOURCE_VIDEO_CAPTURE,
                        PermissionRequest.RESOURCE_AUDIO_CAPTURE).contains(resource);
                }
                if (!allowed) request.deny();
                else super.onPermissionRequest(request);
            }
        });
    }

    void setChromeColor(String color) {
        if (chrome != null) chrome.setColor(color);
    }

    @Override public void onConfigurationChanged(Configuration configuration) {
        super.onConfigurationChanged(configuration);
        applySystemTextSize();
        if (chrome != null) chrome.restore();
    }

    @Override public void onResume() {
        super.onResume();
        if (chrome != null) chrome.restore();
        RoostMessagingService.foreground = true;
        if (updates != null) updates.start();
    }

    @Override public void onPause() {
        RoostMessagingService.foreground = false;
        if (updates != null) updates.stop();
        super.onPause();
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        openPush(intent);
    }

    private void openPush(Intent intent) {
        String path = intent.getStringExtra("roost_path");
        String binding = intent.getStringExtra("roost_binding");
        android.content.SharedPreferences prefs = getSharedPreferences("roost_push", 0);
        if (path != null && prefs.getBoolean("enabled", false) && binding != null
            && binding.equals(prefs.getString("binding", ""))) {
            bridge.getWebView().loadUrl(bridge.getConfig().getServerUrl() + RoostMessagingService.safePath(path));
        }
        intent.removeExtra("roost_path");
        intent.removeExtra("roost_binding");
    }

    @Override public void onDestroy() {
        if (updates != null) updates.destroy();
        super.onDestroy();
    }
}
