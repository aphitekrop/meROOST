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
    static String eventLabel(String event) {
        if (event == null) return "Roost";
        switch (event) {
            case "message": return "Сообщение";
            case "comment": return "Комментарий";
            case "reply": return "Ответ на комментарий";
            case "mention": return "Упоминание";
            case "like": return "Оценка записи";
            case "follow": return "Новый подписчик";
            case "repost": return "Репост";
            case "moderation": return "Модерация";
            case "support": return "Поддержка";
            default: return "Roost";
        }
    }
    static boolean avatarPath(String path) {
        return path != null && path.matches("/api/files/[a-f0-9]{2}/[a-f0-9]{32}\\.webp");
    }
    static String path(String path) {
        return path != null && path.matches("/(messages/[0-9]+|post/[0-9]+|forums/[0-9]+|u/[A-Za-z0-9_]{3,32}|notifications|settings/notifications|moderation(/support)?)?") ? path : "/notifications";
    }
}
