package org.meroost.app;

import org.junit.Test;
import static org.junit.Assert.*;
import static org.meroost.app.UpdatePolicy.Decision.*;

public class UpdatePolicyTest {
    @Test public void firstLaunchAndSameBuildAreQuiet() {
        assertEquals(NONE, UpdatePolicy.decide(null, "first", 2, 2, true, false));
        assertEquals(NONE, UpdatePolicy.decide("first", "first", 2, 2, true, false));
    }
    @Test public void eachDeploymentOffersWebReload() {
        assertEquals(WEB, UpdatePolicy.decide("old", "new", 2, 2, true, false));
        assertEquals(NONE, UpdatePolicy.decide("new", "new", 2, 2, true, false));
    }
    @Test public void higherApkTakesPriorityButOtherPackagesAndDowngradesDoNot() {
        assertEquals(APK, UpdatePolicy.decide("old", "new", 2, 3, true, false));
        assertEquals(NONE, UpdatePolicy.decide("same", "same", 2, 3, true, true));
        assertEquals(NONE, UpdatePolicy.decide("same", "same", 2, 99, false, false));
        assertEquals(NONE, UpdatePolicy.decide("same", "same", 2, 1, true, false));
    }
}
