package main.newsmap.web;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import main.newsmap.web.dto.EventFeedDTO.EventArticleDTO;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import main.newsmap.web.dto.EventFeedDTO.EventUpdateDTO;
import org.sqlite.SQLiteConfig;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Reads one old event from the matching engine's database, which is never written from here. Its map position was only
 * in the live file, so it comes back without one. Callers apply {@link Credits}, as for the live file.
 */
final class EventArchive {
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private EventArchive() {}

    static Optional<EventDTO> find(Path database, String eventId) {
        if (!Files.exists(database)) return Optional.empty();
        SQLiteConfig config = new SQLiteConfig();
        config.setReadOnly(true);
        config.setBusyTimeout(5_000);
        try (Connection connection = config.createConnection("jdbc:sqlite:" + database.toAbsolutePath())) {
            connection.setAutoCommit(false); // One view of all three tables while the worker writes.
            try (PreparedStatement statement = connection.prepareStatement("SELECT * FROM events WHERE event_id = ?")) {
                statement.setString(1, eventId);
                try (ResultSet row = statement.executeQuery()) {
                    return row.next() ? Optional.of(event(connection, row, eventId)) : Optional.empty();
                }
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not read an older event", e);
        }
    }

    private static EventDTO event(Connection connection, ResultSet row, String eventId) throws Exception {
        int count = row.getInt("article_count");
        return new EventDTO(eventId, row.getString("title"), row.getString("status"), row.getString("created_at"),
                row.getString("updated_at"), row.getString("first_published_at"), row.getString("last_published_at"),
                count, count == 0 ? 0 : row.getDouble("confidence_sum") / count,
                0.0, 0.0, "Global / Unresolved", null, "unresolved", "OTHER",
                json(row, "sources", new TypeReference<>() {}), json(row, "entities", new TypeReference<>() {}),
                updates(connection, eventId), articles(connection, eventId), null, null, null);
    }

    private static List<EventUpdateDTO> updates(Connection connection, String eventId) throws Exception {
        List<EventUpdateDTO> updates = new ArrayList<>();
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT * FROM event_updates WHERE event_id = ? ORDER BY created_at, update_id")) {
            statement.setString(1, eventId);
            try (ResultSet row = statement.executeQuery()) {
                while (row.next()) updates.add(new EventUpdateDTO(row.getString("update_id"), row.getString("update_type"),
                        row.getString("created_at"), row.getString("article_id"), row.getString("summary"),
                        json(row, "metadata", new TypeReference<Map<String, Object>>() {})));
            }
        }
        return updates;
    }

    private static List<EventArticleDTO> articles(Connection connection, String eventId) throws Exception {
        List<EventArticleDTO> articles = new ArrayList<>();
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT * FROM event_articles WHERE event_id = ? ORDER BY publish_time, article_id")) {
            statement.setString(1, eventId);
            try (ResultSet row = statement.executeQuery()) {
                while (row.next()) articles.add(new EventArticleDTO(row.getString("article_id"), row.getString("title"),
                        row.getString("source"), row.getString("url"), row.getString("publish_time"),
                        row.getDouble("match_score"), json(row, "match_signals", new TypeReference<>() {}),
                        optional(row, "excerpt"), optional(row, "author"), null, null));
            }
        }
        return articles;
    }

    /** The engine adds these columns on its next run, which may not have happened yet. */
    private static String optional(ResultSet row, String column) throws SQLException {
        for (int i = 1; i <= row.getMetaData().getColumnCount(); i++) {
            if (row.getMetaData().getColumnName(i).equals(column)) return row.getString(i);
        }
        return "";
    }

    private static <T> T json(ResultSet row, String column, TypeReference<T> type) throws Exception {
        return MAPPER.readValue(row.getString(column), type);
    }
}
