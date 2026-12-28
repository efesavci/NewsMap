package feeds;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.time.Duration;
import java.time.Instant;

/** Remembers each feed's validators for conditional requests, and how long to leave a failing feed alone. */
final class FeedStateStore {
    record State(String etag, String lastModified, int failures, Instant retryAt) {
        static final State NEW = new State(null, null, 0, Instant.EPOCH);
    }

    private final Path database;

    FeedStateStore(Path database) {
        this.database = database;
        try {
            if (database.getParent() != null) Files.createDirectories(database.getParent());
            try (Connection connection = open(); var statement = connection.createStatement()) {
                statement.executeUpdate("""
                        CREATE TABLE IF NOT EXISTS feed_state (
                            feed_url TEXT PRIMARY KEY,
                            etag TEXT,
                            last_modified TEXT,
                            failures INTEGER NOT NULL DEFAULT 0,
                            last_failure TEXT,
                            retry_at TEXT NOT NULL,
                            checked_at TEXT NOT NULL
                        )
                        """);
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not initialize feed state at " + database, e);
        }
    }

    State get(String feed) {
        try (Connection connection = open(); var statement = connection.prepareStatement(
                "SELECT etag, last_modified, failures, retry_at FROM feed_state WHERE feed_url = ?")) {
            statement.setString(1, feed);
            try (var row = statement.executeQuery()) {
                return row.next() ? new State(row.getString(1), row.getString(2), row.getInt(3), Instant.parse(row.getString(4)))
                        : State.NEW;
            }
        } catch (SQLException e) {
            throw new IllegalStateException("Could not read feed state", e);
        }
    }

    /** Call only once every new report is on disk, because the next request may answer "not modified". */
    void succeeded(String feed, String etag, String lastModified, Instant now) {
        save(feed, etag, lastModified, 0, null, now, now);
    }

    void failed(String feed, String reason, Duration retryAfter, Instant now) {
        State state = get(feed);
        int failures = state.failures() + 1;
        Duration wait = retryDelay(reason, failures);
        if (retryAfter != null && retryAfter.compareTo(wait) > 0) wait = retryAfter;
        save(feed, state.etag(), state.lastModified(), failures, reason, now.plus(wait), now);
    }

    /**
     * Passing problems wait 25 minutes, doubling up to a day, so the first retry is the next half-hourly run.
     * A refusal, a missing feed or an unreadable one waits 6 hours, then 1, 4 and 7 days.
     */
    static Duration retryDelay(String reason, int failures) {
        int step = Math.min(failures, 7) - 1;
        boolean passing = reason.equals("timeout") || reason.equals("network_error")
                || reason.equals("http_429") || reason.startsWith("http_5");
        return passing ? Duration.ofMinutes(Math.min(25L << step, 24 * 60)) : Duration.ofHours(Math.min(6L << (2 * step), 168));
    }

    private void save(String feed, String etag, String lastModified, int failures, String failure, Instant retryAt, Instant now) {
        try (Connection connection = open(); var statement = connection.prepareStatement(
                "INSERT OR REPLACE INTO feed_state VALUES (?, ?, ?, ?, ?, ?, ?)")) {
            statement.setString(1, feed);
            statement.setString(2, etag);
            statement.setString(3, lastModified);
            statement.setInt(4, failures);
            statement.setString(5, failure);
            statement.setString(6, retryAt.toString());
            statement.setString(7, now.toString());
            statement.executeUpdate();
        } catch (SQLException e) {
            throw new IllegalStateException("Could not save feed state", e);
        }
    }

    private Connection open() throws SQLException {
        return DriverManager.getConnection("jdbc:sqlite:" + database.toAbsolutePath());
    }
}
