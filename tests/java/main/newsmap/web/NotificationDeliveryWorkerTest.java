package main.newsmap.web;

import main.newsmap.web.DeliveryChannel.DeliveryMessage;
import main.newsmap.web.DeliveryChannel.DeliveryResult;
import main.newsmap.web.dto.PersonalizationDTO.DeliveryBundleDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class NotificationDeliveryWorkerTest {
    private static final Instant T0 = Instant.parse("2026-12-07T12:00:00Z");

    @TempDir Path directory;
    private PersonalizationStore store;
    private MutableClock clock;
    private FakeChannel channel;

    @BeforeEach
    void setUp() {
        store = new PersonalizationStore(directory.resolve("personalization.db"));
        clock = new MutableClock(T0);
        channel = new FakeChannel();
    }

    private NotificationDeliveryWorker worker(DeliverySettings settings) {
        return new NotificationDeliveryWorker(store, channel, settings, clock);
    }

    private NotificationDeliveryWorker worker() {
        return worker(DeliverySettings.defaults());
    }

    private String queue(String userId, String eventId, String updateId, String priority, Instant availableAt) {
        var write = store.insertNotification(
                userId, eventId, updateId, "CREATED", priority, "New event on your Radar",
                "Flooding in " + eventId, List.of("Followed location: Spain"), T0.minusSeconds(600).toString()
        );
        store.enqueueDeliveryBundle(userId, eventId, write.notificationId(), priority,
                T0.minusSeconds(600).toString(), availableAt.toString());
        return write.notificationId();
    }

    private DeliveryBundleDTO only(String userId) {
        List<DeliveryBundleDTO> bundles = store.listDeliveryBundles(userId, "ALL");
        assertEquals(1, bundles.size(), "expected exactly one bundle: " + bundles);
        return bundles.getFirst();
    }

    private void preferences(String userId, boolean enabled, String minimum, boolean quiet, String timezone) {
        store.updateNotificationPreferences(userId,
                new NotificationPreferencesRequest(enabled, minimum, quiet, "22:00", "07:00", timezone));
    }

    @Test void deliversDueBundlesOnceAndLeavesFutureOnesQueued() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        queue("bob", "event-2", "u2", "NORMAL", T0.plusSeconds(300));

        var summary = worker().drainOnce();

        assertEquals(1, summary.claimed());
        assertEquals(1, summary.delivered());
        DeliveryBundleDTO delivered = only("alice");
        assertEquals("DELIVERED", delivered.status());
        assertEquals(1, delivered.attemptCount());
        assertEquals(T0.toString(), delivered.deliveredAt());
        assertTrue(delivered.lastError().startsWith("FAKE: "));
        assertEquals("PENDING", only("bob").status());

        // A second run does not resend the delivered bundle.
        assertEquals(0, worker().drainOnce().claimed());
        assertEquals(1, channel.sent.size());
        DeliveryMessage message = channel.sent.getFirst();
        assertEquals(delivered.bundleId(), message.idempotencyKey());
        assertEquals("event-1", message.eventId());
        assertEquals(1, message.notifications().size());
    }

    @Test void retriesWithExponentialBackoffUntilDelivered() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        channel.script(DeliveryResult.retry("timeout"), DeliveryResult.retry("timeout"), DeliveryResult.sent("ok"));

        assertEquals(1, worker().drainOnce().retried());
        DeliveryBundleDTO first = only("alice");
        assertEquals("PENDING", first.status());
        assertEquals(1, first.attemptCount());
        assertEquals("FAKE: timeout", first.lastError());
        assertEquals(T0.plus(Duration.ofMinutes(1)).toString(), first.availableAt());

        clock.set(T0.plusSeconds(59));
        assertEquals(0, worker().drainOnce().claimed(), "must wait for the backoff");

        clock.set(T0.plus(Duration.ofMinutes(1)));
        assertEquals(1, worker().drainOnce().retried());
        assertEquals(clock.instant().plus(Duration.ofMinutes(2)).toString(), only("alice").availableAt());

        clock.set(clock.instant().plus(Duration.ofMinutes(2)));
        assertEquals(1, worker().drainOnce().delivered());
        DeliveryBundleDTO done = only("alice");
        assertEquals("DELIVERED", done.status());
        assertEquals(3, done.attemptCount());
        assertEquals(3, channel.sent.size());
        assertTrue(channel.sent.stream().allMatch(m -> m.idempotencyKey().equals(done.bundleId())),
                "retries reuse the same idempotency key");
    }

    @Test void givesUpAfterMaxAttempts() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        var settings = new DeliverySettings(10, 2, Duration.ofMinutes(1), Duration.ofHours(1), Duration.ofMinutes(5), 0);
        channel.script(DeliveryResult.retry("451 try later"), DeliveryResult.retry("451 try later"));

        assertEquals(1, worker(settings).drainOnce().retried());
        clock.set(T0.plus(Duration.ofMinutes(1)));
        assertEquals(1, worker(settings).drainOnce().failed());

        DeliveryBundleDTO failed = only("alice");
        assertEquals("FAILED", failed.status());
        assertEquals(2, failed.attemptCount());
        assertTrue(failed.lastError().contains("Gave up after 2 attempts"));
        clock.set(T0.plus(Duration.ofDays(1)));
        assertEquals(0, worker(settings).drainOnce().claimed());
    }

    @Test void permanentFailureIsNotRetried() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        channel.script(DeliveryResult.permanentFailure("550 mailbox unavailable"));

        assertEquals(1, worker().drainOnce().failed());
        DeliveryBundleDTO failed = only("alice");
        assertEquals("FAILED", failed.status());
        assertEquals(1, failed.attemptCount());
        assertEquals("FAKE: 550 mailbox unavailable", failed.lastError());
    }

    @Test void adapterExceptionsAreRetried() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        channel.throwNext = new IllegalStateException("boom");

        assertEquals(1, worker().drainOnce().retried());
        DeliveryBundleDTO bundle = only("alice");
        assertEquals("PENDING", bundle.status());
        assertTrue(bundle.lastError().contains("boom"));
    }

    @Test void preferencesAreEnforcedAtSendTime() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        queue("bob", "event-2", "u2", "NORMAL", T0);
        queue("carol", "event-3", "u3", "HIGH", T0);
        preferences("alice", false, "NORMAL", false, "UTC");
        preferences("bob", true, "HIGH", false, "UTC");
        preferences("carol", true, "HIGH", false, "UTC");

        var summary = worker().drainOnce();

        assertEquals(2, summary.skipped());
        assertEquals(1, summary.delivered());
        assertEquals("SKIPPED", only("alice").status());
        assertEquals("Delivery disabled in user preferences", only("alice").lastError());
        assertEquals("SKIPPED", only("bob").status());
        assertEquals("Below the user's minimum priority", only("bob").lastError());
        assertEquals("DELIVERED", only("carol").status());
        assertEquals(List.of("carol"), channel.sent.stream().map(DeliveryMessage::userId).toList());
    }

    @Test void quietHoursDeferNormalBundlesWithoutUsingAnAttempt() {
        Instant lateEvening = Instant.parse("2026-12-07T23:00:00Z");
        clock.set(lateEvening);
        queue("alice", "event-1", "u1", "NORMAL", lateEvening);
        queue("bob", "event-2", "u2", "HIGH", lateEvening);
        preferences("alice", true, "NORMAL", true, "UTC");
        preferences("bob", true, "NORMAL", true, "UTC");

        var summary = worker().drainOnce();

        assertEquals(1, summary.deferred());
        assertEquals(1, summary.delivered());
        DeliveryBundleDTO deferred = only("alice");
        assertEquals("PENDING", deferred.status());
        assertEquals(0, deferred.attemptCount());
        assertEquals("2026-12-08T07:00:00Z", deferred.availableAt());
        assertEquals("DELIVERED", only("bob").status(), "high priority ignores quiet hours");

        clock.set(Instant.parse("2026-12-08T07:00:00Z"));
        assertEquals(1, worker().drainOnce().delivered());
        assertEquals(1, only("alice").attemptCount());
    }

    @Test void bundlesAlreadyReadInTheAppAreSkipped() {
        String notificationId = queue("alice", "event-1", "u1", "NORMAL", T0);
        store.markNotificationRead("alice", notificationId);

        assertEquals(1, worker().drainOnce().skipped());
        assertEquals("Already read in the app", only("alice").lastError());
        assertTrue(channel.sent.isEmpty());
    }

    @Test void channelSkipIsRecorded() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        channel.script(DeliveryResult.skipped("No email address on file"));

        assertEquals(1, worker().drainOnce().skipped());
        assertEquals("SKIPPED", only("alice").status());
        assertEquals("FAKE: No email address on file", only("alice").lastError());
    }

    @Test void crashedClaimsAreReclaimedAfterTheLeaseAndStaleWorkersCannotOverwrite() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        // A worker claims the bundle and then dies before recording an outcome.
        DeliveryBundleDTO stale = store.claimDueDeliveryBundles(T0, 10, Duration.ofMinutes(5)).getFirst();
        assertEquals("SENDING", only("alice").status());

        clock.set(T0.plus(Duration.ofMinutes(4)));
        assertEquals(0, worker().drainOnce().claimed(), "lease still held");

        clock.set(T0.plus(Duration.ofMinutes(5)));
        assertEquals(1, worker().drainOnce().delivered());
        DeliveryBundleDTO delivered = only("alice");
        assertEquals("DELIVERED", delivered.status());
        assertEquals(2, delivered.attemptCount());

        // The original worker wakes up and tries to record a failure with its old lease token.
        assertFalse(store.markDeliveryFailed(stale.bundleId(), stale.attemptCount(), clock.instant(), "late"));
        assertEquals("DELIVERED", only("alice").status());
    }

    @Test void changesArrivingDuringASendOpenANewBundle() {
        queue("alice", "event-1", "u1", "NORMAL", T0);
        DeliveryBundleDTO inFlight = store.claimDueDeliveryBundles(T0, 10, Duration.ofMinutes(5)).getFirst();

        queue("alice", "event-1", "u2", "NORMAL", T0.plusSeconds(300));

        List<DeliveryBundleDTO> pending = store.listDeliveryBundles("alice", "PENDING");
        assertEquals(1, pending.size());
        assertNotEquals(inFlight.bundleId(), pending.getFirst().bundleId());
        assertEquals(1, store.listDeliveryBundles("alice", "SENDING").getFirst().notificationCount());
    }

    @Test void perUserHourlyCapDefersExtraBundles() {
        var settings = new DeliverySettings(10, 6, Duration.ofMinutes(1), Duration.ofHours(6), Duration.ofMinutes(5), 1);
        queue("alice", "event-1", "u1", "HIGH", T0);
        queue("alice", "event-2", "u2", "NORMAL", T0);

        var summary = worker(settings).drainOnce();

        assertEquals(1, summary.delivered());
        assertEquals(1, summary.deferred());
        DeliveryBundleDTO waiting = store.listDeliveryBundles("alice", "PENDING").getFirst();
        assertEquals("event-2", waiting.eventId(), "high priority goes first");
        assertEquals(T0.plus(Duration.ofHours(1)).toString(), waiting.availableAt());
        assertEquals(0, waiting.attemptCount());

        clock.set(T0.plus(Duration.ofHours(1)));
        assertEquals(1, worker(settings).drainOnce().delivered());
    }

    @Test void claimOrderingComparesTimestampsNotStrings() {
        // "...00Z" sorts after "...00.500Z" as text even though it is earlier in time.
        queue("alice", "event-1", "u1", "NORMAL", Instant.parse("2026-12-07T12:00:00.500Z"));
        assertEquals(0, store.claimDueDeliveryBundles(T0, 10, Duration.ofMinutes(5)).size());
        assertEquals(1, store.claimDueDeliveryBundles(T0.plusSeconds(1), 10, Duration.ofMinutes(5)).size());
    }

    @Test void backoffDoublesAndIsCapped() {
        var settings = new DeliverySettings(10, 20, Duration.ofMinutes(1), Duration.ofMinutes(10), Duration.ofMinutes(5), 0);
        assertEquals(Duration.ofMinutes(1), settings.backoffAfter(1));
        assertEquals(Duration.ofMinutes(2), settings.backoffAfter(2));
        assertEquals(Duration.ofMinutes(8), settings.backoffAfter(4));
        assertEquals(Duration.ofMinutes(10), settings.backoffAfter(5));
        assertEquals(Duration.ofMinutes(10), settings.backoffAfter(40));
    }

    private static final class FakeChannel implements DeliveryChannel {
        final List<DeliveryMessage> sent = new ArrayList<>();
        final Deque<DeliveryResult> scripted = new ArrayDeque<>();
        RuntimeException throwNext;

        void script(DeliveryResult... results) {
            scripted.addAll(List.of(results));
        }

        @Override public String name() { return "FAKE"; }

        @Override public DeliveryResult deliver(DeliveryMessage message) {
            sent.add(message);
            if (throwNext != null) {
                RuntimeException error = throwNext;
                throwNext = null;
                throw error;
            }
            return scripted.isEmpty() ? DeliveryResult.sent("accepted") : scripted.removeFirst();
        }
    }

    private static final class MutableClock extends Clock {
        private Instant now;

        MutableClock(Instant now) { this.now = now; }

        void set(Instant value) { now = value; }

        @Override public ZoneId getZone() { return ZoneOffset.UTC; }
        @Override public Clock withZone(ZoneId zone) { return this; }
        @Override public Instant instant() { return now; }
    }
}
