package main.newsmap.web;

import java.time.Instant;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class FeedHealthControllerTest {
    @Test
    void distinguishesWaitingQuietAndLateChecks() {
        Instant now = Instant.parse("2026-12-14T08:30:00Z");
        assertEquals("WAITING", FeedHealthController.describe(null, now).state());
        assertEquals("OK", FeedHealthController.describe(now.minusSeconds(2699), now).state());
        assertEquals("STALE", FeedHealthController.describe(now.minusSeconds(2700), now).state());
        assertEquals("STALE", FeedHealthController.describe(now.minusSeconds(3899), now).state());
        assertEquals("OVERDUE", FeedHealthController.describe(now.minusSeconds(3900), now).state());
        assertEquals(0, FeedHealthController.describe(now.plusSeconds(60), now).ageMinutes());
    }
}
