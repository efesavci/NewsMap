package main.newsmap.web;

import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import org.springframework.scheduling.support.CronExpression;

/**
 * Decides from the wall clock when a scheduled run is due. Java's own timers stand still while a Mac sleeps, so a
 * timer set for the next half hour fires late by the time slept. Runs missed in one sleep are caught up with one run.
 */
final class RunClock {
    /** Ticks further apart than this mean that the computer slept. */
    static final Duration SLEEP_GAP = Duration.ofSeconds(20);

    private final CronExpression cron;
    private final ZoneId zone;
    private Instant lastTick;
    private Instant next;

    /** A cron of "-" never runs, as in Spring. */
    RunClock(String cron, String zone, Instant now) {
        this.cron = "-".equals(cron.strip()) ? null : CronExpression.parse(cron);
        this.zone = ZoneId.of(zone);
        this.lastTick = now;
        this.next = after(now);
    }

    synchronized boolean due(Instant now) {
        // The network may not be back on the first tick after a wake, and a failed feed waits 25 minutes.
        boolean justWoke = Duration.between(lastTick, now).compareTo(SLEEP_GAP) > 0;
        lastTick = now;
        if (next == null || now.isBefore(next) || justWoke) return false;
        next = after(now);
        return true;
    }

    private Instant after(Instant now) {
        var following = cron == null ? null : cron.next(now.atZone(zone));
        return following == null ? null : following.toInstant();
    }
}
