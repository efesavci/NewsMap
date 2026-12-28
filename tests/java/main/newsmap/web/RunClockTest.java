package main.newsmap.web;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import org.junit.jupiter.api.Test;

class RunClockTest {
    private static final String HALF_HOURLY = "0 */30 * * * *";

    private static Instant at(String time) {
        return Instant.parse("2026-12-28T" + time + "Z");
    }

    @Test
    void runsOncePerSlotWhileAwake() {
        RunClock clock = new RunClock(HALF_HOURLY, "UTC", at("05:00:03"));
        int runs = 0;
        for (Instant now = at("05:00:08"); now.isBefore(at("06:29:59")); now = now.plusSeconds(5)) if (clock.due(now)) runs++;
        assertEquals(2, runs);
    }

    @Test
    void catchesUpOnceOnTheSecondTickAfterSleep() {
        RunClock clock = new RunClock(HALF_HOURLY, "UTC", at("05:31:00"));
        assertFalse(clock.due(at("05:31:05")));
        // Asleep past four slots.
        assertFalse(clock.due(at("07:41:10")));
        assertTrue(clock.due(at("07:41:15")));
        assertFalse(clock.due(at("07:41:20")));
        // The next slot is on time again, without another catch-up.
        for (Instant now = at("07:41:25"); now.isBefore(at("08:00:00")); now = now.plusSeconds(5)) assertFalse(clock.due(now));
        assertTrue(clock.due(at("08:00:00")));
    }

    @Test
    void sleepWithinOneSlotCausesNoExtraRun() {
        RunClock clock = new RunClock(HALF_HOURLY, "UTC", at("05:01:00"));
        assertFalse(clock.due(at("05:20:00")));
        assertFalse(clock.due(at("05:20:05")));
    }

    @Test
    void aDashNeverRuns() {
        RunClock clock = new RunClock("-", "UTC", at("05:00:00"));
        assertFalse(clock.due(at("05:00:05")));
        assertFalse(clock.due(at("05:00:10")));
    }

    @Test
    void followsTheConfiguredZone() {
        RunClock clock = new RunClock("0 0 6 * * *", "Europe/Berlin", at("04:59:50"));
        assertFalse(clock.due(at("04:59:55")));
        assertTrue(clock.due(at("05:00:00")));
    }
}
