package main.newsmap.web;

import com.fasterxml.jackson.databind.ObjectMapper;
import crawler.CrawlLedger;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import storage.Article;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** NM-054: what must hold for saved stories, alerts and re-imports once live events are retired. */
class SavedRetentionTest {
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @TempDir Path directory;

    private EventDTO event(String updateId) throws Exception {
        Map<String, Object> update = Map.of("updateId", updateId, "type", "CREATED",
                "createdAt", Instant.now().plusSeconds(3600).toString(), "articleId", "article-1",
                "summary", "Event created from its first report", "metadata", Map.of("source", "example.com"));
        Map<String, Object> article = Map.of("articleId", "article-1", "title", "Floods close the coast road",
                "source", "example.com", "url", "https://example.com/report",
                "publishTime", "2026-12-01T08:00:00Z", "excerpt", "Water rose overnight.");
        return MAPPER.readValue(MAPPER.writeValueAsString(Map.of(
                "id", "evt_flood", "title", "Floods close the coast road", "status", "ACTIVE", "articleCount", 1,
                "category", "DISASTER", "sources", List.of("example.com"), "entities", List.of(),
                "updates", List.of(update), "articles", List.of(article))), EventDTO.class);
    }

    @Test void oneReaderUnsavingLeavesTheOtherReadersCopy() throws Exception {
        Path database = directory.resolve("personalization.db");
        var store = new SavedEventStore(database);
        EventDTO event = event("u1");
        store.save("alice", event);
        store.save("bob", event);
        assertTrue(store.archive("bob", "evt_flood", true));

        // The live event is gone from here on. The store holds no link to it, only its own copy.
        store.remove("alice", "evt_flood");
        var reopened = new SavedEventStore(database);
        assertTrue(reopened.list("alice").isEmpty());
        var kept = reopened.list("bob").getFirst();
        assertTrue(kept.archived());
        assertEquals(event, kept.event());
        assertEquals("https://example.com/report", kept.event().articles().getFirst().url());
        assertEquals("Water rose overnight.", kept.event().articles().getFirst().excerpt());
        assertTrue(reopened.archive("bob", "evt_flood", false));
        assertFalse(reopened.list("bob").getFirst().archived());
    }

    @Test void deletingOneAccountLeavesTheOtherReadersCopy() throws Exception {
        Path database = directory.resolve("personalization.db");
        new PersonalizationStore(database);
        var store = new SavedEventStore(database);
        store.save("alice", event("u1"));
        store.save("bob", event("u1"));
        new AccountDataStore(List.of(database)).delete("alice");
        assertTrue(store.list("alice").isEmpty());
        assertEquals(1, store.list("bob").size());
    }

    @Test void alertsOutliveTheirEventButARebuiltEventAlertsAgain() throws Exception {
        var store = new PersonalizationStore(directory.resolve("personalization.db"));
        var service = new NotificationService(store);
        store.follow("alice", "CATEGORY", "DISASTER");
        assertEquals(1, service.refreshUser("alice", List.of(event("u1"))).created());

        assertEquals(0, service.refreshUser("alice", List.of()).created());
        assertEquals("Floods close the coast road", store.listNotifications("alice", false).getFirst().body());

        // Restored rows keep their update ids and stay quiet. A re-import gets new ones and repeats the alert.
        assertEquals(0, service.refreshUser("alice", List.of(event("u1"))).created());
        assertEquals(1, service.refreshUser("alice", List.of(event("u2"))).created());
        assertEquals(2, store.listNotifications("alice", false).size());
    }

    @Test void theUrlLedgerAloneStopsAReportFromComingBack() throws Exception {
        Path database = directory.resolve("crawl-ledger.db");
        String url = "https://example.com/report";
        var ledger = new CrawlLedger(database);
        assertTrue(ledger.claimIfNew(url));
        ledger.record(new Article("article-1", url, "Title", "Body", "example.com", "2026-12-01", "2026-12-01"));
        assertFalse(new CrawlLedger(database).claimIfNew(url + "?utm_source=feed"));
        // With the ledger gone or trimmed too early, the same report counts as new.
        Files.delete(database);
        assertTrue(new CrawlLedger(database).claimIfNew(url));
    }
}
