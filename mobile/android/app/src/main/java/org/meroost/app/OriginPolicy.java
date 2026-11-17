package org.meroost.app;

import java.net.URI;
import java.net.URISyntaxException;

final class OriginPolicy {
    private OriginPolicy() { }

    static boolean trusted(String candidate, String server) {
        if (candidate == null || server == null) return false;
        try {
            URI url = new URI(candidate);
            URI origin = new URI(server);
            return "https".equals(url.getScheme()) && "https".equals(origin.getScheme())
                && url.getUserInfo() == null && origin.getUserInfo() == null
                && url.getHost() != null && url.getHost().equalsIgnoreCase(origin.getHost())
                && port(url) == port(origin);
        } catch (URISyntaxException error) { return false; }
    }

    static boolean mediaUrl(String candidate, String server) {
        if (!trusted(candidate, server)) return false;
        try {
            String path = new URI(candidate).getPath();
            if (path == null || !path.startsWith("/api/files/") || path.contains("\\")) return false;
            for (String segment : path.split("/")) {
                if (segment.equals(".") || segment.equals("..")) return false;
            }
            return true;
        } catch (URISyntaxException error) { return false; }
    }

    private static int port(URI url) {
        return url.getPort() == -1 ? 443 : url.getPort();
    }
}
