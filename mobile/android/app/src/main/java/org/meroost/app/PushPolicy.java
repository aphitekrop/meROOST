package org.meroost.app;

final class PushPolicy {
    static boolean display(boolean enabled, String expected, String received, boolean foreground, boolean test) {
        return enabled && received != null && !received.isEmpty() && received.equals(expected) && (!foreground || test);
    }
    static String notificationText(String value, String fallback, int limit) {
        if (value == null) return fallback;
        String text = value.replaceAll("[\\p{Cntrl}\\s]+", " ").trim();
        if (text.isEmpty()) return fallback;
        return text.length() <= limit ? text : text.substring(0, limit - 1) + "…";
    }
    static String path(String path) {
        return path != null && path.matches("/(messages/[0-9]+|post/[0-9]+|forums/[0-9]+|notifications|settings/notifications)?") ? path : "/notifications";
    }
}
