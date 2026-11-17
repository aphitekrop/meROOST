package org.meroost.app;

final class UpdatePolicy {
    enum Decision { NONE, WEB, APK }

    static Decision decide(String seen, String current, int installed, int latest,
                           boolean samePackage, boolean alreadyOffered) {
        if (samePackage && latest > installed && !alreadyOffered) return Decision.APK;
        if (seen != null && !seen.equals(current)) return Decision.WEB;
        return Decision.NONE;
    }
}
