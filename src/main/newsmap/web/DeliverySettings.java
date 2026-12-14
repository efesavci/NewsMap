package main.newsmap.web;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Duration;

/** Tunables for the delivery worker; see newsmap.delivery.* in application.properties. */
@Component
public class DeliverySettings {
    private final int batchSize;
    private final int maxAttempts;
    private final Duration initialBackoff;
    private final Duration maxBackoff;
    private final Duration lease;
    private final int maxPerUserPerHour;

    public DeliverySettings(
            @Value("${newsmap.delivery.batch-size:50}") int batchSize,
            @Value("${newsmap.delivery.max-attempts:6}") int maxAttempts,
            @Value("${newsmap.delivery.initial-backoff:PT1M}") Duration initialBackoff,
            @Value("${newsmap.delivery.max-backoff:PT6H}") Duration maxBackoff,
            @Value("${newsmap.delivery.lease:PT5M}") Duration lease,
            @Value("${newsmap.delivery.max-per-user-per-hour:6}") int maxPerUserPerHour
    ) {
        if (batchSize < 1) throw new IllegalArgumentException("newsmap.delivery.batch-size must be at least 1");
        if (maxAttempts < 1) throw new IllegalArgumentException("newsmap.delivery.max-attempts must be at least 1");
        this.batchSize = batchSize;
        this.maxAttempts = maxAttempts;
        this.initialBackoff = initialBackoff;
        this.maxBackoff = maxBackoff;
        this.lease = lease;
        this.maxPerUserPerHour = maxPerUserPerHour;
    }

    public static DeliverySettings defaults() {
        return new DeliverySettings(50, 6, Duration.ofMinutes(1), Duration.ofHours(6), Duration.ofMinutes(5), 6);
    }

    public int batchSize() { return batchSize; }
    public int maxAttempts() { return maxAttempts; }
    public Duration lease() { return lease; }
    /** Zero or less disables the per-user rate limit. */
    public int maxPerUserPerHour() { return maxPerUserPerHour; }

    /** Exponential backoff: initial, 2x, 4x, ... capped at maxBackoff. {@code attempt} counts from 1. */
    public Duration backoffAfter(int attempt) {
        int exponent = Math.max(0, Math.min(attempt - 1, 30));
        Duration delay = initialBackoff.multipliedBy(1L << exponent);
        return delay.compareTo(maxBackoff) > 0 ? maxBackoff : delay;
    }
}
