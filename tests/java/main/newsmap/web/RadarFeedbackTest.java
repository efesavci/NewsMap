package main.newsmap.web;

import com.fasterxml.jackson.databind.ObjectMapper;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import main.newsmap.web.dto.PersonalizationDTO.FollowDTO;
import main.newsmap.web.dto.PersonalizationDTO.RadarFeedbackDTO;
import main.newsmap.web.dto.PersonalizationDTO.RadarFeedbackRequest;
import main.newsmap.web.dto.PersonalizationDTO.RadarItemDTO;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.web.server.ResponseStatusException;

import java.nio.file.Path;
import java.time.Instant;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class RadarFeedbackTest {
    private static final Instant NOW = Instant.parse("2026-12-07T12:00:00Z");
    @TempDir Path directory;

    private static EventDTO event(String id, String category, String location, List<String> entities) throws Exception {
        String published = NOW.minusSeconds(3600).toString();
        String json = """
            {"id":"%s","title":"Story %s","status":"ACTIVE","lastPublishedAt":"%s","articleCount":3,
             "confidence":0.9,"lat":50.4,"lon":30.5,"location":"%s","category":"%s",
             "sources":["example.com","news.test"],"entities":%s,
             "articles":[{"articleId":"a-%s","title":"Report","url":"https://example.com/%s","publishTime":"%s"}]}
            """.formatted(id, id, published, location, category,
                new ObjectMapper().writeValueAsString(entities), id, id, published);
        return new ObjectMapper().readValue(json, EventDTO.class);
    }

    private static FollowDTO follow(String type, String value) {
        return new FollowDTO(type, value, NOW.toString(), "ALL");
    }

    private static RadarFeedbackDTO feedback(String type, String value, String action) {
        return new RadarFeedbackDTO(type, value, action, NOW.toString());
    }

    private static List<String> ids(List<RadarItemDTO> items) {
        return items.stream().map(item -> item.event().id()).toList();
    }

    private List<EventDTO> events() throws Exception {
        return List.of(
                event("war", "CONFLICT", "Kyiv, Ukraine", List.of("Ukraine", "NATO")),
                event("vote", "POLITICS", "Berlin, Germany", List.of("Bundestag")),
                event("storm", "WEATHER", "Lviv, Ukraine", List.of("Ukraine"))
        );
    }

    @Test void mutedEventNeverAppearsEvenWhenDirectlyFollowed() throws Exception {
        var items = RadarController.rankEvents(events(),
                List.of(follow("EVENT", "war"), follow("LOCATION", "Ukraine")),
                List.of(feedback("EVENT", "war", "MUTE")), NOW, 100);
        assertEquals(List.of("storm"), ids(items));
    }

    @Test void mutedEntityRemovesEveryMatchingEventInDiscoveryAndFollowedFeeds() throws Exception {
        var mute = List.of(feedback("ENTITY", "ukraine", "MUTE"));
        assertEquals(List.of("vote"), ids(RadarController.rankEvents(events(), List.of(), mute, NOW, 100)));
        assertEquals(List.of(), ids(RadarController.rankEvents(events(),
                List.of(follow("LOCATION", "Ukraine")), mute, NOW, 100)));
    }

    @Test void mutedCategoryLocationAndSourceAreFiltered() throws Exception {
        assertFalse(ids(RadarController.rankEvents(events(), List.of(),
                List.of(feedback("CATEGORY", "weather", "MUTE")), NOW, 100)).contains("storm"));
        assertEquals(List.of("vote"), ids(RadarController.rankEvents(events(), List.of(),
                List.of(feedback("LOCATION", "Ukraine", "MUTE")), NOW, 100)));
        assertTrue(RadarController.rankEvents(events(), List.of(),
                List.of(feedback("SOURCE", "news.test", "MUTE")), NOW, 100).isEmpty());
    }

    @Test void showLessLikeThisRanksLowerWithAnInspectableReason() throws Exception {
        var follows = List.of(follow("LOCATION", "Ukraine"));
        var baseline = RadarController.rankEvents(events(), follows, List.of(), NOW, 100);
        var tuned = RadarController.rankEvents(events(), follows,
                List.of(feedback("CATEGORY", "CONFLICT", "LESS")), NOW, 100);

        assertEquals(2, tuned.size(), "show less keeps the event but demotes it");
        assertEquals("war", tuned.getLast().event().id());
        RadarItemDTO war = tuned.getLast();
        double before = baseline.stream().filter(item -> item.event().id().equals("war")).findFirst().orElseThrow().score();
        assertEquals(before - RadarController.LESS_PENALTY, war.score(), 1e-6);
        assertTrue(war.reasons().contains("Followed Location: Ukraine"));
        assertTrue(war.reasons().contains("Showing less Category: CONFLICT"));
        assertTrue(tuned.stream().allMatch(item -> !item.reasons().isEmpty() && item.score() >= 0));
    }

    @Test void feedbackPersistsReplacesActionAndIsIsolatedByUser() {
        Path database = directory.resolve("personalization.db");
        var store = new PersonalizationStore(database);
        store.addRadarFeedback("alice", "entity", " NATO ", "less");
        store.addRadarFeedback("alice", "ENTITY", "nato", "MUTE");
        store.addRadarFeedback("alice", "EVENT", "war", "MUTE");
        store.addRadarFeedback("alice", "EVENT", "war", "MUTE");

        var reopened = new PersonalizationStore(database);
        var feedback = reopened.getProfile("alice").radarFeedback();
        assertEquals(2, feedback.size());
        assertTrue(feedback.stream().allMatch(item -> item.action().equals("MUTE")));
        assertEquals("NATO", feedback.stream().filter(item -> item.type().equals("ENTITY")).findFirst().orElseThrow().value());
        assertTrue(reopened.getProfile("bob").radarFeedback().isEmpty());

        reopened.removeRadarFeedback("alice", "ENTITY", "nato");
        assertEquals(List.of("war"), reopened.getProfile("alice").radarFeedback().stream().map(RadarFeedbackDTO::value).toList());
    }

    @Test void feedbackRejectsUnknownActionsAndTypes() {
        var store = new PersonalizationStore(directory.resolve("invalid.db"));
        assertThrows(IllegalArgumentException.class, () -> store.addRadarFeedback("alice", "ENTITY", "NATO", "HIDE"));
        assertThrows(IllegalArgumentException.class, () -> store.addRadarFeedback("alice", "PERSON", "NATO", "MUTE"));
        assertThrows(IllegalArgumentException.class, () -> store.addRadarFeedback("alice", "ENTITY", " ", "MUTE"));
    }

    @Test void feedbackRoutesRequireTheProfileOwner() {
        var store = new PersonalizationStore(directory.resolve("owner.db"));
        var controller = new PersonalizationController(store, null);
        var request = new RadarFeedbackRequest("EVENT", "war", "MUTE");
        assertThrows(ResponseStatusException.class, () -> controller.addRadarFeedback("alice", request, null));
        assertThrows(ResponseStatusException.class, () -> controller.addRadarFeedback("alice", request, () -> "bob"));
        assertThrows(ResponseStatusException.class, () -> controller.removeRadarFeedback("alice", "EVENT", "war", () -> "bob"));
        assertEquals(1, controller.addRadarFeedback("alice", request, () -> "alice").radarFeedback().size());
        assertTrue(controller.removeRadarFeedback("alice", "EVENT", "war", () -> "alice").radarFeedback().isEmpty());
    }
}
