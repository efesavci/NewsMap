package main.newsmap.web;

import static org.junit.jupiter.api.Assertions.*;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.util.List;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CreditsTest {
    @TempDir Path folder;

    private static final String EVENT = """
        {"id":"e","title":"T","articleCount":3,"confidence":0.5,"articles":[
          {"articleId":"known","title":"A","source":"www.scidev.net","url":"https://www.scidev.net/a","matchScore":1.0,"excerpt":"Text","author":"Ana Ruiz"},
          {"articleId":"unknown","title":"B","source":"oc-media.org","url":"https://oc-media.org/b","matchScore":1.0,"excerpt":"Text"%s},
          {"articleId":"other","title":"C","source":"www.theguardian.com","url":"https://www.theguardian.com/c","matchScore":1.0,"excerpt":"Text"}],
         "locationEvidence":[{"articleId":"known","quote":"1"},{"articleId":"unknown","quote":"2"},{"articleId":"other","quote":"3"}]}""";

    @Test void hidesTextWhoseAuthorIsUnknownAndKeepsTheLink() throws Exception {
        for (String author : List.of("", ",\"author\":\"\"", ",\"author\":\"  \"")) {
            EventDTO event = Credits.apply(new ObjectMapper().readValue(EVENT.formatted(author), EventDTO.class));
            assertEquals(List.of("Text", "", "Text"), event.articles().stream().map(a -> a.excerpt()).toList());
            assertEquals(List.of("1", "3"), event.locationEvidence().stream().map(quote -> quote.get("quote")).toList());
            assertEquals("https://oc-media.org/b", event.articles().get(1).url());
            assertEquals("CC BY-NC 4.0", event.articles().get(1).licence());
            assertEquals("Ana Ruiz", event.articles().get(0).author());
            assertNull(event.articles().get(2).licence());
        }
    }

    @Test void hidesQuotesWhoseReportIsNotInTheEvent() throws Exception {
        String evidence = "\"locationEvidence\":[{\"articleId\":\"gone\",\"quote\":\"1\"},{\"quote\":\"2\"},{\"articleId\":\"here\",\"quote\":\"3\"}]";
        String report = "{\"articleId\":\"here\",\"source\":\"www.theguardian.com\",\"matchScore\":1.0}";
        String noId = "{\"source\":\"www.theguardian.com\",\"matchScore\":1.0}";
        for (var row : java.util.Map.of("[" + report + "," + noId + "]", List.of("3"), "[]", List.of(), "null", List.of()).entrySet()) {
            EventDTO event = Credits.apply(new ObjectMapper().readValue(
                    "{\"id\":\"e\",\"articles\":" + row.getKey() + "," + evidence + "}", EventDTO.class));
            assertEquals(row.getValue(), event.locationEvidence().stream().map(quote -> quote.get("quote")).toList());
        }
    }

    @Test void savedStoriesFromOlderAndNewerVersionsStayReadable() throws Exception {
        Path database = folder.resolve("saved.db");
        var store = new SavedEventStore(database);
        try (var connection = DriverManager.getConnection("jdbc:sqlite:" + database);
             var insert = connection.prepareStatement("INSERT INTO saved_events (user_id, event_id, saved_at, event_json) VALUES ('u', ?, ?, ?)")) {
            String old = EVENT.formatted("");
            String newer = old.replace("\"id\":\"e\"", "\"id\":\"e\",\"addedLater\":{\"x\":1}").replace("\"title\":\"C\"", "\"title\":\"C\",\"addedLater\":1");
            for (String[] row : new String[][] {{"old", "1", old}, {"newer", "2", newer}}) {
                for (int i = 0; i < 3; i++) insert.setString(i + 1, row[i]);
                insert.executeUpdate();
            }
        }
        var saved = store.list("u");
        assertEquals(2, saved.size());
        for (var item : saved) {
            assertEquals(3, item.event().articles().size());
            assertEquals("", item.event().articles().get(1).excerpt());
        }
        // Without a licensed report nothing new is written, so an older version can read the story too.
        String plain = new ObjectMapper().writeValueAsString(saved.getFirst().event().articles().get(2));
        assertFalse(plain.contains("author") || plain.contains("licence"), plain);
    }
}
