package org.meroost.app;
import org.junit.Test;
import static org.junit.Assert.*;
public class PushPolicyTest {
    @Test public void logoutAndOldAccountCannotDisplayQueuedPush() {
        assertFalse(PushPolicy.display(false, "old", "old", false, false));
        assertFalse(PushPolicy.display(true, "new", "old", false, false));
        assertFalse(PushPolicy.display(true, "", null, false, false));
        assertTrue(PushPolicy.display(true, "new", "new", false, false));
    }
    @Test public void foregroundIsQuietExceptExplicitTest() {
        assertFalse(PushPolicy.display(true, "a", "a", true, false));
        assertTrue(PushPolicy.display(true, "a", "a", true, true));
    }
    @Test public void notificationPreviewHasSafeFallbackAndBounds() {
        assertEquals("Новое сообщение", PushPolicy.notificationText(null, "Новое сообщение", 20));
        assertEquals("Roost", PushPolicy.notificationText("  ", "Roost", 20));
        assertEquals("Привет мир", PushPolicy.notificationText("Привет\nмир", "Roost", 20));
        assertEquals("abcd…", PushPolicy.notificationText("abcdefgh", "Roost", 5));
    }
    @Test public void notificationCannotNavigateOutsideAllowedRoutes() {
        assertEquals("/messages/12", PushPolicy.path("/messages/12"));
        for (String value : new String[] {null, "//evil.example", "https://evil.example", "/api/files/secret", "/messages/../admin"}) {
            assertEquals("/notifications", PushPolicy.path(value));
        }
    }
}
