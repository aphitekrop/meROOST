package org.meroost.app;

import org.junit.Test;
import static org.junit.Assert.*;

public class OriginPolicyTest {
    private final String server = "https://meroost.duckdns.org";

    @Test public void acceptsOnlySameHttpsOrigin() {
        assertTrue(OriginPolicy.trusted(server + "/messages/1?view=all", server));
        assertTrue(OriginPolicy.trusted("https://meroost.duckdns.org:443/api/files/test", server));
        assertFalse(OriginPolicy.trusted("https://meroost.duckdns.org:8443/", server));
        assertFalse(OriginPolicy.trusted("http://meroost.duckdns.org/", server));
        assertFalse(OriginPolicy.trusted("https://meroost.duckdns.org.example.com/", server));
        assertFalse(OriginPolicy.trusted("https://meroost.duckdns.org@example.com/", server));
        assertFalse(OriginPolicy.trusted("https://someone@meroost.duckdns.org/", server));
        assertFalse(OriginPolicy.trusted("https://example.com/", server));
    }

    @Test public void mediaCannotEscapeProtectedPath() {
        assertTrue(OriginPolicy.mediaUrl(server + "/api/files/avatars/test.png?access=2", server));
        for (String value : new String[] {server + "/api/settings/export", server + "/api/files/../settings", server + "/api/files/%2e%2e/settings", "https://example.com/api/files/test"}) {
            assertFalse(OriginPolicy.mediaUrl(value, server));
        }
    }

    @Test public void rejectsLocalAndMalformedUrls() {
        for (String value : new String[] {null, "", "/api/files/test", "javascript:alert(1)", "file:///etc/passwd", "content://private", "data:text/html,test", "https://bad host/"}) {
            assertFalse(OriginPolicy.trusted(value, server));
        }
    }
}
