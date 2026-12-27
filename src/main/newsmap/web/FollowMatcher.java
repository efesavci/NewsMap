package main.newsmap.web;

import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import main.newsmap.web.dto.PersonalizationDTO.FollowDTO;

import java.util.Locale;

final class FollowMatcher {
    private FollowMatcher() {}

    static boolean matches(EventDTO event, FollowDTO follow) {
        return matches(event, follow.type(), follow.value());
    }

    /** Matches an event against any subject (follow, mute, or "show less") by type and value. */
    static boolean matches(EventDTO event, String type, String rawValue) {
        String value = rawValue.toLowerCase(Locale.ROOT);
        return switch (type) {
            case "EVENT" -> event.id().equalsIgnoreCase(rawValue);
            case "CATEGORY" -> event.category() != null && event.category().equalsIgnoreCase(rawValue);
            case "AREA" -> FollowArea.parse(rawValue).contains(event);
            case "LOCATION" -> event.location() != null && place(event.location()).contains(place(value));
            case "ENTITY" -> event.entities() != null && event.entities().stream()
                    .anyMatch(entity -> entity.equalsIgnoreCase(rawValue));
            case "SOURCE" -> event.sources() != null && event.sources().stream()
                    .anyMatch(source -> source.equalsIgnoreCase(rawValue));
            default -> false;
        };
    }

    /** Saved follows may hold the short country names used before the GeoNames lookup. */
    private static String place(String label) {
        return label.toLowerCase(Locale.ROOT)
                .replaceFirst(", uk$", ", united kingdom")
                .replaceFirst(", usa$", ", united states");
    }

    static String reason(FollowDTO follow) {
        return "Followed " + label(follow.type()) + ": " + follow.value();
    }

    static String label(String type) {
        return type.charAt(0) + type.substring(1).toLowerCase(Locale.ROOT);
    }
}
