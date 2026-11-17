package org.meroost.app;

final class PushPolicy {
    static boolean display(boolean enabled, String expected, String received, boolean foreground, boolean test) {
        return enabled && received != null && !received.isEmpty() && received.equals(expected) && (!foreground || test);
    }
    static String path(String path) {
        return path != null && path.matches("/(messages/[0-9]+|post/[0-9]+|forums/[0-9]+|notifications|settings/notifications)?") ? path : "/notifications";
    }
}
