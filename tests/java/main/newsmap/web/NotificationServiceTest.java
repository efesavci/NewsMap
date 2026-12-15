package main.newsmap.web;

import com.fasterxml.jackson.databind.ObjectMapper;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationDTO;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** NM-015: alert de-duplication for replays, repeated feeds and reopened events. */
class NotificationServiceTest {
    private static final String USER = "nm015-user";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @TempDir Path directory;
    private PersonalizationStore store;
    private NotificationService service;
    private String later;

    @BeforeEach
    void setUp() {
        store = new PersonalizationStore(directory.resolve("personalization.db"));
        service = new NotificationService(store);
        // Updates must be newer than the follow to be eligible.
        later = Instant.now().plusSeconds(3600).toString();
    }

    private Map<String, Object> update(String id, String type, String articleId, Map<String, Object> metadata) {
        return Map.of("updateId", id, "type", type, "createdAt", later, "articleId", articleId,
                "summary", type, "metadata", metadata);
    }

    private EventDTO event(List<Map<String, Object>> updates) throws Exception {
        Map<String, Object> event = Map.of(
                "id", "evt_flood", "title", "Floods hit Valencia region", "status", "ACTIVE",
                "articleCount", 3, "category", "DISASTER", "sources", List.of("alpha.test", "beta.test"),
                "entities", List.of("Valencia"), "updates", updates);
        return MAPPER.readValue(MAPPER.writeValueAsString(event), EventDTO.class);
    }

    private List<NotificationDTO> notifications() {
        return store.listNotifications(USER, false);
    }

    @Test void reopeningReportYieldsOneAlertNotTwo() throws Exception {
        store.follow(USER, "CATEGORY", "DISASTER");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_ADDED", "a2", Map.of("source", "beta.test", "sourceAdded", true)),
                update("u2", "REOPENED", "a2", Map.of("previousStatus", "DORMANT")))));
        assertEquals(1, service.refreshUser(USER, feed).created());
        assertEquals(List.of("REOPENED"), notifications().stream().map(NotificationDTO::type).toList());
    }

    @Test void newSourceWithoutReopeningStillAlerts() throws Exception {
        store.follow(USER, "CATEGORY", "DISASTER");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_ADDED", "a2", Map.of("source", "beta.test", "sourceAdded", true)),
                update("u2", "REOPENED", "a1", Map.of("previousStatus", "DORMANT")))));
        assertEquals(2, service.refreshUser(USER, feed).created());
    }

    @Test void repeatedSameSourceCopyNeverAlerts() throws Exception {
        store.follow(USER, "EVENT", "evt_flood");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_REPEATED", "a1-copy", Map.of("source", "alpha.test", "sourceAdded", false)))));
        assertEquals(0, service.refreshUser(USER, feed).created());
    }

    @Test void lateBackfilledReportNeverAlerts() throws Exception {
        store.follow(USER, "CATEGORY", "DISASTER");
        store.follow(USER, "EVENT", "evt_flood");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_BACKFILLED", "a-late", Map.of("source", "gamma.test", "sourceAdded", true)))));
        assertEquals(0, service.refreshUser(USER, feed).created());
    }

    @Test void refreshingTheSameFeedTwiceIsIdempotent() throws Exception {
        store.follow(USER, "EVENT", "evt_flood");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_ADDED", "a2", Map.of("source", "alpha.test", "sourceAdded", false)))));
        assertEquals(1, service.refreshUser(USER, feed).created());
        assertEquals(0, service.refreshUser(USER, feed).created());
        assertEquals(1, notifications().size());
    }

    @Test void sameSourceReportIsNotCalledANewSource() throws Exception {
        store.follow(USER, "EVENT", "evt_flood");
        var feed = List.of(event(List.of(
                update("u1", "REPORT_ADDED", "a2", Map.of("source", "alpha.test", "sourceAdded", false)),
                update("u2", "REPORT_ADDED", "a3", Map.of("source", "gamma.test", "sourceAdded", true)))));
        service.refreshUser(USER, feed);
        var titles = notifications().stream().map(NotificationDTO::title).sorted().toList();
        assertEquals(List.of("A followed event has a new report", "A followed event has a new source"), titles);
    }
}
