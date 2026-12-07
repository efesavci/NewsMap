package main.newsmap.web;

import main.newsmap.web.DeliveryChannel.DeliveryMessage;
import main.newsmap.web.DeliveryChannel.DeliveryResult;
import main.newsmap.web.dto.PersonalizationDTO.DeliveryBundleDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesDTO;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;

/**
 * Drains the notification outbox. Each run claims due bundles, re-checks the user's preferences
 * at send time, hands the bundle to the channel adapter, and records an audit state:
 * DELIVERED, SKIPPED (with a reason), FAILED (with the last error), or back to PENDING for a
 * retry with exponential backoff. Bundles are claimed with a lease, so a crashed run's bundles
 * are picked up again once the lease expires.
 */
@Component
@EnableScheduling
@ConditionalOnProperty(name = "newsmap.delivery.enabled", havingValue = "true")
public class NotificationDeliveryWorker {
    public record RunSummary(int claimed, int delivered, int retried, int failed, int skipped, int deferred) {}

    private final PersonalizationStore store;
    private final DeliveryChannel channel;
    private final DeliverySettings settings;
    private final Clock clock;

    @Autowired
    public NotificationDeliveryWorker(PersonalizationStore store, EmailDeliveryChannel channel, DeliverySettings settings) {
        this(store, channel, settings, Clock.systemUTC());
    }

    NotificationDeliveryWorker(PersonalizationStore store, DeliveryChannel channel, DeliverySettings settings, Clock clock) {
        this.store = store;
        this.channel = channel;
        this.settings = settings;
        this.clock = clock;
    }

    @Scheduled(
            fixedDelayString = "${newsmap.delivery.poll-interval:PT30S}",
            initialDelayString = "${newsmap.delivery.initial-delay:PT20S}"
    )
    public void runScheduled() {
        try {
            RunSummary summary = drainOnce();
            if (summary.claimed() > 0) {
                System.out.printf("[NotificationDeliveryWorker] %s%n", summary);
            }
        } catch (Exception e) {
            System.err.printf("[NotificationDeliveryWorker] Delivery run failed: %s%n", e.getMessage());
        }
    }

    /** Claims and processes at most one batch of due bundles. */
    public synchronized RunSummary drainOnce() {
        Instant now = clock.instant();
        List<DeliveryBundleDTO> bundles = store.claimDueDeliveryBundles(now, settings.batchSize(), settings.lease());
        int delivered = 0, retried = 0, failed = 0, skipped = 0, deferred = 0;
        for (DeliveryBundleDTO bundle : bundles) {
            Disposition disposition;
            try {
                disposition = process(bundle);
            } catch (Exception e) {
                // Bookkeeping failed (for example, the database was briefly locked). The lease will
                // expire and the bundle will be claimed again, so nothing is lost.
                System.err.printf("[NotificationDeliveryWorker] Could not process %s: %s%n",
                        bundle.bundleId(), e.getMessage());
                continue;
            }
            switch (disposition) {
                case DELIVERED -> delivered++;
                case RETRIED -> retried++;
                case FAILED -> failed++;
                case SKIPPED -> skipped++;
                case DEFERRED -> deferred++;
                case LEASE_LOST -> { }
            }
        }
        return new RunSummary(bundles.size(), delivered, retried, failed, skipped, deferred);
    }

    private enum Disposition { DELIVERED, RETRIED, FAILED, SKIPPED, DEFERRED, LEASE_LOST }

    private Disposition process(DeliveryBundleDTO bundle) {
        String id = bundle.bundleId();
        int attempt = bundle.attemptCount();
        Instant now = clock.instant();

        // Preferences are enforced at send time, not only when the bundle was queued.
        NotificationPreferencesDTO preferences = store.getNotificationPreferences(bundle.userId());
        if (!preferences.deliveryEnabled()) {
            return skip(id, attempt, now, "Delivery disabled in user preferences");
        }
        if ("HIGH".equals(preferences.minimumPriority()) && !"HIGH".equals(bundle.priority())) {
            return skip(id, attempt, now, "Below the user's minimum priority");
        }
        Instant allowedAt = QuietHours.nextAllowedAt(preferences, bundle.priority(), now);
        if (allowedAt.isAfter(now)) {
            return store.deferDelivery(id, attempt, now, allowedAt) ? Disposition.DEFERRED : Disposition.LEASE_LOST;
        }

        Instant rateLimitedUntil = rateLimitedUntil(bundle.userId(), now);
        if (rateLimitedUntil != null) {
            return store.deferDelivery(id, attempt, now, rateLimitedUntil) ? Disposition.DEFERRED : Disposition.LEASE_LOST;
        }

        List<NotificationDTO> notifications = store.listNotificationsByIds(bundle.userId(), bundle.notificationIds());
        if (notifications.isEmpty()) {
            return skip(id, attempt, now, "Bundled notifications no longer exist");
        }
        List<NotificationDTO> unread = notifications.stream().filter(item -> item.readAt() == null).toList();
        if (unread.isEmpty()) {
            return skip(id, attempt, now, "Already read in the app");
        }

        DeliveryResult result;
        try {
            result = channel.deliver(new DeliveryMessage(
                    id, id, bundle.userId(), bundle.eventId(), bundle.priority(), attempt, unread
            ));
        } catch (Exception e) {
            result = DeliveryResult.retry("Adapter error: " + e.getClass().getSimpleName() + ": " + e.getMessage());
        }
        if (result == null) result = DeliveryResult.retry("Adapter returned no result");

        Instant finishedAt = clock.instant();
        String detail = channel.name() + ": " + (result.detail() == null ? "" : result.detail());
        return switch (result.outcome()) {
            case SENT -> store.markDeliveryDelivered(id, attempt, finishedAt, detail)
                    ? Disposition.DELIVERED : Disposition.LEASE_LOST;
            case SKIPPED -> skip(id, attempt, finishedAt, detail);
            case PERMANENT_FAILURE -> store.markDeliveryFailed(id, attempt, finishedAt, detail)
                    ? Disposition.FAILED : Disposition.LEASE_LOST;
            case RETRY -> {
                if (attempt >= settings.maxAttempts()) {
                    yield store.markDeliveryFailed(id, attempt, finishedAt,
                            "Gave up after " + attempt + " attempts. Last error: " + detail)
                            ? Disposition.FAILED : Disposition.LEASE_LOST;
                }
                Instant retryAt = finishedAt.plus(settings.backoffAfter(attempt));
                yield store.scheduleDeliveryRetry(id, attempt, finishedAt, retryAt, detail)
                        ? Disposition.RETRIED : Disposition.LEASE_LOST;
            }
        };
    }

    private Disposition skip(String id, int attempt, Instant now, String reason) {
        return store.markDeliverySkipped(id, attempt, now, reason) ? Disposition.SKIPPED : Disposition.LEASE_LOST;
    }

    /** Returns when the user may receive the next delivery, or null if they are under the hourly cap. */
    private Instant rateLimitedUntil(String userId, Instant now) {
        int cap = settings.maxPerUserPerHour();
        if (cap <= 0) return null;
        Duration window = Duration.ofHours(1);
        List<Instant> recent = store.listDeliveredAtSince(userId, now.minus(window));
        if (recent.size() < cap) return null;
        // The window frees a slot when the oldest delivery that keeps the user at the cap ages out.
        return recent.get(recent.size() - cap).plus(window);
    }
}
