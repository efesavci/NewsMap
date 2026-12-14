package main.newsmap.web;

import org.springframework.stereotype.Component;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Exports and deletes everything stored about one user. Instead of a hand-kept table list, it finds
 * every table with a {@code user_id} column in each database, so a table added later is covered
 * by both export and deletion automatically.
 */
@Component
public class AccountDataStore {
    /** Columns never included in an export. */
    static final Set<String> SECRET_COLUMNS = Set.of("password_hash");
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
                    List<Map<String, Object>> rows = rows(connection, table, userId);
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

    private static List<Map<String, Object>> rows(Connection connection, String table, String userId) throws Exception {
        List<Map<String, Object>> rows = new ArrayList<>();
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT * FROM " + quote(table) + " WHERE user_id = ? ORDER BY rowid")) {
            statement.setString(1, userId);
            try (ResultSet result = statement.executeQuery()) {
                ResultSetMetaData meta = result.getMetaData();
                while (result.next()) {
                    Map<String, Object> row = new LinkedHashMap<>();
                    for (int column = 1; column <= meta.getColumnCount(); column++) {
                        String name = meta.getColumnName(column);
                        if (SECRET_COLUMNS.contains(name.toLowerCase())) continue;
                        row.put(name, result.getObject(column));
                    }
                    rows.add(row);
                }
            }
        }
        return rows;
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
