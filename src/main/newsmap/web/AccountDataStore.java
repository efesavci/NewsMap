package main.newsmap.web;

import org.springframework.stereotype.Component;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Exports and deletes what is stored about one user.
 *
 * Deletion finds every table with a {@code user_id} column, so a table added later is erased too.
 * Export is an explicit allowlist: only columns listed in {@link #EXPORT_FIELDS} leave the server,
 * so a new private column or table stays out until someone classifies it. Every user column must
 * appear in EXPORT_FIELDS or {@link #PRIVATE_FIELDS}; a test fails on any unclassified column.
 */
@Component
public class AccountDataStore {
    /** Columns returned by an export, per table, in output order. */
    static final Map<String, List<String>> EXPORT_FIELDS = orderedMap(
            "users", List.of("user_id", "display_name", "created_at", "onboarding_complete"),
            "accounts", List.of("user_id", "email", "created_at", "last_login_at"),
            "follows", List.of("user_id", "follow_type", "value", "notification_level", "created_at"),
            "notification_preferences", List.of("user_id", "delivery_enabled", "minimum_priority",
                    "quiet_hours_enabled", "quiet_start", "quiet_end", "timezone", "updated_at"),
            "notifications", List.of("notification_id", "user_id", "event_id", "notification_type", "priority",
                    "title", "body", "reasons", "event_updated_at", "created_at", "read_at"),
            "notification_outbox", List.of("bundle_id", "user_id", "event_id", "channel", "priority",
                    "notification_count", "status", "attempt_count", "created_at", "updated_at", "delivered_at"),
            "radar_feedback", List.of("user_id", "feedback_type", "value", "action", "created_at"),
            "saved_events", List.of("user_id", "event_id", "saved_at", "archived", "event_json"),
            "event_feedback", List.of("feedback_id", "user_id", "event_id", "article_id", "verdict", "created_at")
    );
    /** Columns deliberately kept out of exports: secrets and internal bookkeeping. */
    static final Map<String, Set<String>> PRIVATE_FIELDS = Map.of(
            "accounts", Set.of("password_hash", "session_version"),
            "notifications", Set.of("update_id", "outbox_eligible"),
            "notification_outbox", Set.of("open_key", "notification_ids", "first_event_at", "last_event_at",
                    "available_at", "last_error")
    );
    /** Parent table removed last so foreign keys from the other tables never block deletion. */
    private static final String USERS_TABLE = "users";

    private final List<Path> databases;

    public AccountDataStore() {
        this(List.of(Path.of("data/personalization.db"), Path.of("data/event-quality.db")));
    }

    AccountDataStore(List<Path> databases) {
        this.databases = databases.stream().map(Path::toAbsolutePath).toList();
    }

    /** Rows per table, oldest first, without secret columns. Tables with no rows are omitted. */
    public synchronized Map<String, List<Map<String, Object>>> export(String userId) {
        requireUserId(userId);
        Map<String, List<Map<String, Object>>> tables = new LinkedHashMap<>();
        for (Path database : databases) {
            if (!Files.exists(database)) continue;
            try (Connection connection = open(database)) {
                for (String table : userTables(connection)) {
                    List<String> fields = EXPORT_FIELDS.get(table);
                    if (fields == null) continue;
                    List<Map<String, Object>> rows = rows(connection, table, fields, userId);
                    if (rows.isEmpty()) continue;
                    String key = tables.containsKey(table) ? stem(database) + "." + table : table;
                    tables.put(key, rows);
                }
            } catch (Exception e) {
                throw new IllegalStateException("Could not export account data", e);
            }
        }
        return tables;
    }

    /** Deletes every row for the user, one transaction per database. Returns rows removed per table. */
    public synchronized Map<String, Integer> delete(String userId) {
        requireUserId(userId);
        Map<String, Integer> removed = new LinkedHashMap<>();
        for (Path database : databases) {
            if (!Files.exists(database)) continue;
            try (Connection connection = open(database)) {
                try (Statement pragma = connection.createStatement()) {
                    pragma.execute("PRAGMA foreign_keys = ON");
                }
                connection.setAutoCommit(false);
                try {
                    List<String> tables = new ArrayList<>(userTables(connection));
                    // Children first, the users table last.
                    tables.sort((a, b) -> Boolean.compare(a.equals(USERS_TABLE), b.equals(USERS_TABLE)));
                    for (String table : tables) {
                        try (PreparedStatement statement = connection.prepareStatement(
                                "DELETE FROM " + quote(table) + " WHERE user_id = ?")) {
                            statement.setString(1, userId);
                            int count = statement.executeUpdate();
                            if (count > 0) removed.merge(table, count, Integer::sum);
                        }
                    }
                    connection.commit();
                } catch (Exception e) {
                    connection.rollback();
                    throw e;
                }
            } catch (Exception e) {
                throw new IllegalStateException("Could not delete account data", e);
            }
        }
        return removed;
    }

    /** Tables in this database that have a user_id column, in schema order. */
    static List<String> userTables(Connection connection) throws Exception {
        List<String> names = new ArrayList<>();
        try (Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")) {
            while (result.next()) names.add(result.getString(1));
        }
        List<String> withUser = new ArrayList<>();
        for (String name : names) {
            try (Statement statement = connection.createStatement();
                 ResultSet columns = statement.executeQuery("PRAGMA table_info(" + quote(name) + ")")) {
                while (columns.next()) {
                    if ("user_id".equalsIgnoreCase(columns.getString("name"))) {
                        withUser.add(name);
                        break;
                    }
                }
            }
        }
        return withUser;
    }

    /** Every user-table column that is neither exported nor marked private, as {@code table.column}. */
    static List<String> unclassifiedColumns(Connection connection) throws Exception {
        List<String> unclassified = new ArrayList<>();
        for (String table : userTables(connection)) {
            List<String> exported = EXPORT_FIELDS.getOrDefault(table, List.of());
            Set<String> hidden = PRIVATE_FIELDS.getOrDefault(table, Set.of());
            for (String column : columns(connection, table)) {
                if (!exported.contains(column) && !hidden.contains(column)) unclassified.add(table + "." + column);
            }
        }
        return unclassified;
    }

    private static List<String> columns(Connection connection, String table) throws Exception {
        List<String> names = new ArrayList<>();
        try (Statement statement = connection.createStatement();
             ResultSet columns = statement.executeQuery("PRAGMA table_info(" + quote(table) + ")")) {
            while (columns.next()) names.add(columns.getString("name"));
        }
        return names;
    }

    private static List<Map<String, Object>> rows(
            Connection connection, String table, List<String> fields, String userId
    ) throws Exception {
        List<String> present = columns(connection, table);
        List<String> selected = fields.stream().filter(present::contains).toList();
        List<Map<String, Object>> rows = new ArrayList<>();
        if (selected.isEmpty()) return rows;
        String select = String.join(", ", selected.stream().map(AccountDataStore::quote).toList());
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT " + select + " FROM " + quote(table) + " WHERE user_id = ? ORDER BY rowid")) {
            statement.setString(1, userId);
            try (ResultSet result = statement.executeQuery()) {
                while (result.next()) {
                    Map<String, Object> row = new LinkedHashMap<>();
                    for (int column = 1; column <= selected.size(); column++) {
                        row.put(selected.get(column - 1), result.getObject(column));
                    }
                    rows.add(row);
                }
            }
        }
        return rows;
    }

    private static Map<String, List<String>> orderedMap(Object... pairs) {
        Map<String, List<String>> map = new LinkedHashMap<>();
        for (int i = 0; i < pairs.length; i += 2) {
            @SuppressWarnings("unchecked") List<String> fields = (List<String>) pairs[i + 1];
            map.put((String) pairs[i], fields);
        }
        return java.util.Collections.unmodifiableMap(map);
    }

    private static String quote(String identifier) {
        return "\"" + identifier.replace("\"", "\"\"") + "\"";
    }

    private static String stem(Path database) {
        String name = database.getFileName().toString();
        int dot = name.lastIndexOf('.');
        return dot > 0 ? name.substring(0, dot) : name;
    }

    private static void requireUserId(String userId) {
        if (userId == null || userId.isBlank()) throw new IllegalArgumentException("userId is required");
    }

    private static Connection open(Path database) throws Exception {
        return DriverManager.getConnection("jdbc:sqlite:" + database);
    }
}
