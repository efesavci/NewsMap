package main.newsmap.web;

import feeds.FeedSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** Old events that left the live file. The schema is the one event_store.py creates, before the author column. */
class EventArchiveTest {
    @TempDir Path directory;
    private Path database;

    @BeforeEach
    void setUp() throws Exception {
        database = directory.resolve("events.db");
        run("""
            CREATE TABLE events (event_id TEXT PRIMARY KEY, title TEXT, status TEXT, created_at TEXT, updated_at TEXT,
                first_published_at TEXT, last_published_at TEXT, article_count INTEGER, confidence_sum REAL,
                centroid BLOB, centroid_dim INTEGER, title_tokens TEXT, entities TEXT, sources TEXT)""", """
            CREATE TABLE event_articles (article_id TEXT PRIMARY KEY, event_id TEXT, title TEXT, source TEXT, url TEXT,
                publish_time TEXT, matched_at TEXT, match_score REAL, match_signals TEXT, excerpt TEXT NOT NULL DEFAULT '')""", """
            CREATE TABLE event_updates (update_id TEXT PRIMARY KEY, event_id TEXT, update_type TEXT, created_at TEXT,
                article_id TEXT, summary TEXT, metadata TEXT)""", """
            INSERT INTO events VALUES ('evt_old', 'Floods close the road', 'ARCHIVED', 'c', 'u', 'f', 'l', 2, 1.9,
                x'00', 1, '[]', '["valencia"]', '["example.com"]')""", """
            INSERT INTO event_articles VALUES
                ('b', 'evt_old', 'Second', 'example.com', 'https://example.com/b', '2026-11-02', 'm', 0.9, '{"semantic": 0.9}', 'Later.'),
                ('a', 'evt_old', 'First', 'example.com', 'https://example.com/a', '2026-11-01', 'm', 1.0, '{"seed": 1.0}', 'Water rose.'),
                ('x', 'evt_other', 'Other', 'example.com', NULL, '2026-11-01', 'm', 1.0, '{}', '')""", """
            INSERT INTO event_updates VALUES ('u1', 'evt_old', 'CREATED', 'c', 'a', 'Created', '{"sourceAdded": true}')""");
    }

    private void run(String... statements) throws Exception {
        try (var connection = DriverManager.getConnection("jdbc:sqlite:" + database); var statement = connection.createStatement()) {
            for (String sql : statements) statement.executeUpdate(sql);
        }
    }

    @Test void readsAWholeEventWithoutAPlace() throws Exception {
        byte[] before = Files.readAllBytes(database);
        var event = EventArchive.find(database, "evt_old").orElseThrow();
        assertEquals("Floods close the road", event.title());
        assertEquals(0.95, event.confidence(), 1e-9);
        assertEquals("unresolved", event.locationMethod());
        assertEquals(java.util.List.of("a", "b"), event.articles().stream().map(article -> article.articleId()).toList());
        assertEquals("Water rose.", event.articles().getFirst().excerpt());
        assertEquals(true, event.updates().getFirst().metadata().get("sourceAdded"));
        assertArrayEquals(before, Files.readAllBytes(database));
    }

    @Test void unknownEventOrMissingDatabaseIsEmpty() {
        assertTrue(EventArchive.find(database, "evt_none' OR '1'='1").isEmpty());
        Path missing = directory.resolve("missing.db");
        assertTrue(EventArchive.find(missing, "evt_old").isEmpty());
        assertFalse(Files.exists(missing));
    }

    @Test void creditRulesStillHideTextWithoutItsAuthor() throws Exception {
        var licences = Map.of(FeedSource.site("example.com"), new FeedSource.Licence("CC BY", "https://example.org/by"));
        var hidden = Credits.apply(EventArchive.find(database, "evt_old").orElseThrow(), licences);
        assertEquals("", hidden.articles().getFirst().excerpt());
        run("ALTER TABLE event_articles ADD COLUMN author TEXT NOT NULL DEFAULT ''",
                "UPDATE event_articles SET author = 'A. Writer' WHERE article_id = 'a'");
        var shown = Credits.apply(EventArchive.find(database, "evt_old").orElseThrow(), licences);
        assertEquals("Water rose.", shown.articles().getFirst().excerpt());
        assertEquals("A. Writer", shown.articles().getFirst().author());
        assertEquals("", shown.articles().get(1).excerpt());
    }

    @Test void anOldEventCanStillBeSaved() {
        var store = new SavedEventStore(directory.resolve("personalization.db"));
        var event = EventArchive.find(database, "evt_old").orElseThrow();
        store.save("alice", event);
        assertEquals(event.articles().size(), store.list("alice").getFirst().event().articles().size());
    }
}
