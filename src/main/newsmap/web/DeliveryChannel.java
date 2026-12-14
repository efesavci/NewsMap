package main.newsmap.web;

import main.newsmap.web.dto.PersonalizationDTO.NotificationDTO;

import java.util.List;

/**
 * A channel-specific adapter (email today, web push later) that turns one outbox bundle into a
 * message for one user. Adapters must not throw for expected failures; they classify the outcome
 * so the worker can decide between delivered, retry, give up, or skip.
 */
public interface DeliveryChannel {

    /** Stable channel name recorded in audit details, e.g. {@code EMAIL}. */
    String name();

    DeliveryResult deliver(DeliveryMessage message);

    /**
     * @param idempotencyKey stable across retries of the same bundle; adapters should pass it to
     *                       the provider (a Message-ID header, an idempotency header) so a resend
     *                       after a crash can be recognized downstream.
     */
    record DeliveryMessage(
            String bundleId,
            String idempotencyKey,
            String userId,
            String eventId,
            String priority,
            int attempt,
            List<NotificationDTO> notifications
    ) {}

    enum Outcome {
        /** The provider accepted the message. */
        SENT,
        /** A transient failure, such as a timeout or a 4xx SMTP reply. Try again later. */
        RETRY,
        /** Retrying cannot help, such as a rejected address or a hard bounce. */
        PERMANENT_FAILURE,
        /** Nothing to send for this user on this channel, such as no address on file. */
        SKIPPED
    }

    record DeliveryResult(Outcome outcome, String detail) {
        public static DeliveryResult sent(String detail) { return new DeliveryResult(Outcome.SENT, detail); }
        public static DeliveryResult retry(String detail) { return new DeliveryResult(Outcome.RETRY, detail); }
        public static DeliveryResult permanentFailure(String detail) {
            return new DeliveryResult(Outcome.PERMANENT_FAILURE, detail);
        }
        public static DeliveryResult skipped(String detail) { return new DeliveryResult(Outcome.SKIPPED, detail); }
    }
}
