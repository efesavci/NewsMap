package main.newsmap.web;

import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesDTO;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/** Quiet-hours arithmetic shared by queueing (NotificationService) and sending (the delivery worker). */
final class QuietHours {
    private QuietHours() {}

    /**
     * Returns {@code candidate} if a NORMAL-priority delivery may happen then, otherwise the end of
     * the quiet window that contains it. HIGH priority is never held back.
     */
    static Instant nextAllowedAt(NotificationPreferencesDTO preferences, String priority, Instant candidate) {
        if ("HIGH".equals(priority) || !preferences.quietHoursEnabled()) return candidate;

        ZoneId zone = ZoneId.of(preferences.timezone());
        ZonedDateTime local = candidate.atZone(zone);
        LocalTime start = LocalTime.parse(preferences.quietStart());
        LocalTime end = LocalTime.parse(preferences.quietEnd());
        if (!within(local.toLocalTime(), start, end)) return candidate;

        LocalDate endDate = local.toLocalDate();
        if (start.isAfter(end) && !local.toLocalTime().isBefore(start)) {
            endDate = endDate.plusDays(1);
        }
        ZonedDateTime quietEnd = ZonedDateTime.of(endDate, end, zone);
        if (!quietEnd.isAfter(local)) quietEnd = quietEnd.plusDays(1);
        return quietEnd.toInstant();
    }

    static boolean within(LocalTime value, LocalTime start, LocalTime end) {
        if (start.equals(end)) return true;
        if (start.isBefore(end)) return !value.isBefore(start) && value.isBefore(end);
        return !value.isBefore(start) || value.isBefore(end);
    }
}
