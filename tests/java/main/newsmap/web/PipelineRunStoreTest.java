package main.newsmap.web;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import org.junit.jupiter.api.Test;

class PipelineRunStoreTest {
    @Test
    void olderDatabasesGainTheReasonsColumnOnce() throws Exception {
        try (Connection connection = DriverManager.getConnection("jdbc:sqlite::memory:")) {
            connection.createStatement().executeUpdate("CREATE TABLE pipeline_source_runs (source TEXT)");
            connection.createStatement().executeUpdate("INSERT INTO pipeline_source_runs VALUES ('old')");
            PipelineRunStore.addReasonsColumn(connection);
            PipelineRunStore.addReasonsColumn(connection);
            ResultSet row = connection.createStatement().executeQuery("SELECT reasons FROM pipeline_source_runs");
            assertTrue(row.next());
            assertEquals("{}", row.getString(1));
        }
    }
}
