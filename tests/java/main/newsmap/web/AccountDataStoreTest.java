package main.newsmap.web;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;

import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class AccountDataStoreTest {
    @TempDir Path directory;
    Path personalization;
    Path quality;
    AccountDataStore data;

    static void seed(Path personalization, Path quality, String userId, String email) throws Exception {
        var store = new PersonalizationStore(personalization);
        var accounts = new AccountStore(personalization);
        var created = accounts.signup(email, "correct horse battery", userId, new BCryptPasswordEncoder(4));
        // Rename the generated account id so the test controls it, keeping foreign keys consistent.
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + personalization)) {
            var statement = connection.createStatement();
            statement.execute("PRAGMA foreign_keys = OFF");
            statement.executeUpdate("UPDATE users SET user_id = '" + userId + "' WHERE user_id = '" + created.userId() + "'");
            statement.executeUpdate("UPDATE accounts SET user_id = '" + userId + "' WHERE user_id = '" + created.userId() + "'");
        }
        store.completeOnboarding(userId, List.of("POLITICS"));
        store.follow(userId, "LOCATION", "Spain");
        store.addRadarFeedback(userId, "ENTITY", "NATO", "MUTE");
        store.getNotificationPreferences(userId);
        var write = store.insertNotification(userId, "event-1", "update-" + userId, "CREATED", "HIGH",
                "New event on your Radar", "Flooding in Valencia", List.of("Followed location: Spain"),
                "2026-12-07T10:00:00Z");
        store.enqueueDeliveryBundle(userId, "event-1", write.notificationId(), "HIGH",
                "2026-12-07T10:00:00Z", "2026-12-07T10:05:00Z");
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + personalization)) {
            connection.createStatement().executeUpdate("""
                    CREATE TABLE IF NOT EXISTS saved_events (user_id TEXT NOT NULL, event_id TEXT NOT NULL,
                    saved_at TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0, event_json TEXT NOT NULL,
                    PRIMARY KEY (user_id, event_id))""");
            connection.createStatement().executeUpdate("INSERT INTO saved_events VALUES ('" + userId
                    + "', 'event-1', '2026-12-07T11:00:00Z', 0, '{}')");
        }
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + quality)) {
            connection.createStatement().executeUpdate("""
                    CREATE TABLE IF NOT EXISTS event_feedback (feedback_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    event_id TEXT NOT NULL, article_id TEXT NOT NULL, verdict TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE (user_id, article_id))""");
            connection.createStatement().executeUpdate("INSERT INTO event_feedback VALUES ('fb-" + userId + "', '"
                    + userId + "', 'event-1', 'article-1', 'WRONG_EVENT', '2026-12-07T12:00:00Z')");
        }
    }

    static long rowsFor(Path database, String userId) throws Exception {
        long total = 0;
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + database)) {
            for (String table : AccountDataStore.userTables(connection)) {
                var statement = connection.prepareStatement("SELECT COUNT(*) FROM \"" + table + "\" WHERE user_id = ?");
                statement.setString(1, userId);
                var result = statement.executeQuery();
                result.next();
                total += result.getLong(1);
            }
        }
        return total;
    }

    @BeforeEach void setUp() throws Exception {
        personalization = directory.resolve("personalization.db");
        quality = directory.resolve("event-quality.db");
        seed(personalization, quality, "alice", "alice@example.com");
        seed(personalization, quality, "bob", "bob@example.com");
        data = new AccountDataStore(List.of(personalization, quality));
    }

    @Test void exportsEveryUserTableWithoutSecretsOrOtherUsers() {
        Map<String, List<Map<String, Object>>> export = data.export("alice");
        assertEquals(List.of("users", "notifications", "follows", "notification_preferences", "notification_outbox",
                "radar_feedback", "accounts", "saved_events", "event_feedback"), List.copyOf(export.keySet()));
        export.values().forEach(rows -> rows.forEach(row -> {
            assertEquals("alice", row.get("user_id"));
            assertFalse(row.containsKey("password_hash"));
        }));
        assertEquals("alice@example.com", export.get("accounts").getFirst().get("email"));
        assertTrue(export.get("follows").stream()
                .anyMatch(row -> "LOCATION".equals(row.get("follow_type")) && "Spain".equals(row.get("value"))));
        assertEquals("WRONG_EVENT", export.get("event_feedback").getFirst().get("verdict"));
    }

    @Test void deleteRemovesEveryRowForTheUserOnly() throws Exception {
        long bobBefore = rowsFor(personalization, "bob") + rowsFor(quality, "bob");
        Map<String, Integer> removed = data.delete("alice");
        assertEquals(1, removed.get("users"));
        assertEquals(1, removed.get("accounts"));
        assertEquals(1, removed.get("event_feedback"));
        assertEquals(0, rowsFor(personalization, "alice"));
        assertEquals(0, rowsFor(quality, "alice"));
        assertEquals(bobBefore, rowsFor(personalization, "bob") + rowsFor(quality, "bob"));
        assertTrue(data.export("alice").isEmpty());
        assertTrue(data.delete("alice").isEmpty(), "deleting again is a no-op");
        assertTrue(new AccountStore(personalization).findByUserId("alice").isEmpty());
    }

    @Test void newTablesAreDeletedButNeverExportedUntilClassified() throws Exception {
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + personalization)) {
            connection.createStatement().executeUpdate("CREATE TABLE web_push_devices (user_id TEXT, endpoint TEXT)");
            connection.createStatement().executeUpdate("INSERT INTO web_push_devices VALUES ('alice', 'https://push.example/1')");
        }
        assertFalse(data.export("alice").containsKey("web_push_devices"));
        data.delete("alice");
        assertEquals(0, rowsFor(personalization, "alice"));
    }

    @Test void newPrivateColumnsStayOutOfExports() throws Exception {
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + personalization)) {
            connection.createStatement().executeUpdate("ALTER TABLE accounts ADD COLUMN recovery_secret TEXT");
            connection.createStatement().executeUpdate("UPDATE accounts SET recovery_secret = 'do-not-export'");
            connection.createStatement().executeUpdate("ALTER TABLE follows ADD COLUMN internal_score REAL");
        }
        String export = data.export("alice").toString();
        assertFalse(export.contains("recovery_secret"));
        assertFalse(export.contains("do-not-export"));
        assertFalse(export.contains("internal_score"));
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + personalization)) {
            assertEquals(java.util.Set.of("accounts.recovery_secret", "follows.internal_score"),
                    java.util.Set.copyOf(AccountDataStore.unclassifiedColumns(connection)));
        }
    }

    @Test void everyCurrentColumnIsClassified() throws Exception {
        // Fails when a store adds a user column: list it in EXPORT_FIELDS or PRIVATE_FIELDS.
        for (Path database : List.of(personalization, quality)) {
            try (Connection connection = DriverManager.getConnection("jdbc:sqlite:" + database)) {
                assertEquals(List.of(), AccountDataStore.unclassifiedColumns(connection), database.toString());
            }
        }
    }

    @Test void exportContainsOnlyAllowlistedFields() {
        data.export("alice").forEach((table, rows) -> rows.forEach(row ->
                assertTrue(AccountDataStore.EXPORT_FIELDS.get(table).containsAll(row.keySet()), table)));
        var outbox = data.export("alice").get("notification_outbox").getFirst();
        assertFalse(outbox.containsKey("last_error"));
        assertFalse(outbox.containsKey("open_key"));
    }

    @Test void missingDatabasesAreSkipped() {
        var partial = new AccountDataStore(List.of(personalization, directory.resolve("absent.db")));
        assertFalse(partial.export("alice").isEmpty());
        assertFalse(directory.resolve("absent.db").toFile().exists());
    }
}
