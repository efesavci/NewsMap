package feeds;

import static org.junit.jupiter.api.Assertions.*;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class FeedSourceTest {
    @TempDir Path folder;

    private static final String FEED = "{\"host\": \"%s\", \"feeds\": [\"%s\"]}";

    @Test void repositoryFeedsLeaveOutEveryPausedPublisher() throws IOException {
        var hosts = FeedSource.load(FeedSource.FOLDER, FeedSource.PAUSED_FOLDERS).stream().map(FeedSource::host).toList();
        assertFalse(hosts.isEmpty());
        // The rule is checked against the paused files, so a renamed or emptied folder must fail here.
        for (String name : List.of("ap", "bbc", "dw", "aljazeera")) {
            var json = new ObjectMapper().readTree(Path.of("configs/newsConfigs/paused/" + name + ".json").toFile());
            assertFalse(hosts.contains(URI.create(json.path("baseUrl").asText()).getHost()), name);
        }
    }

    @Test void refusesAPausedPublisherUnderAnyOfItsHosts() throws IOException {
        Path paused = Files.createDirectories(folder.resolve("paused"));
        Files.writeString(paused.resolve("x.json"), "{\"baseUrl\": \"https://www.paused.example/news\"}");
        for (String[] pair : new String[][] {
                {"www.paused.example", "https://feeds.other.example/rss"},
                {"news.other.example", "https://rss.paused.example/all"}}) {
            Files.writeString(folder.resolve("on.json"), FEED.formatted(pair[0], pair[1]));
            var error = assertThrows(IOException.class, () -> FeedSource.load(folder, List.of(paused)));
            assertTrue(error.getMessage().contains("publisher is paused"), error.getMessage());
        }
        Files.writeString(folder.resolve("on.json"), FEED.formatted("notpaused.example", "https://notpaused.example/rss"));
        assertEquals(1, FeedSource.load(folder, List.of(paused)).size());
    }

    @Test void waitingPublishersAreValidButNotRead() throws IOException {
        var on = FeedSource.load(FeedSource.FOLDER, FeedSource.PAUSED_FOLDERS).stream().map(FeedSource::host).toList();
        var waiting = FeedSource.load(FeedSource.FOLDER.resolve("waiting"), FeedSource.PAUSED_FOLDERS);
        assertFalse(waiting.isEmpty());
        for (var source : waiting) assertFalse(on.contains(source.host()), source.host());
    }

    @Test void addedPublishersKeepOnlyWhatTheirTermsCover() throws IOException {
        var mapper = new ObjectMapper();
        var justice = mapper.readValue(Path.of("configs/feeds/justiceinfo.json").toFile(), FeedSource.class);
        assertTrue(justice.excludesCategory(List.of("AFP News Feed")));
        for (String wire : List.of("AFP", "afp", "JusticeInfo.net with AFP", "Agence France-Presse")) {
            assertTrue(justice.excludesAuthor(List.of(wire)), wire);
        }
        assertFalse(justice.excludesAuthor(List.of("Hannah El-Hitami")));
        var scidev = mapper.readValue(Path.of("configs/feeds/waiting/scidev.json").toFile(), FeedSource.class);
        assertFalse(scidev.excludes("https://www.scidev.net/global/news/a-report"));
        assertTrue(scidev.excludes("https://www.scidev.net/global/supported-content/an-advert"));
        assertTrue(scidev.excludes("https://www.scidev.net/asia-pacific/news/a-report"));
        assertFalse(scidev.excludes("https://www.scidev.net/global/features/a-report"));
        var oc = mapper.readValue(Path.of("configs/feeds/waiting/oc-media.json").toFile(), FeedSource.class);
        assertFalse(oc.excludesCategory(List.of("Georgia", "#Main Hot Topic")));
        assertTrue(oc.excludesCategory(List.of("#main-paid-content")));
    }

    @Test void refusesPlainHttpAndIncompleteConfigs() throws IOException {
        for (String json : List.of(FEED.formatted("a.example", "http://a.example/rss"), "{\"host\": \"a.example\"}")) {
            Files.writeString(folder.resolve("a.json"), json);
            assertThrows(IOException.class, () -> FeedSource.load(folder, List.of()), json);
        }
    }

    @Test void unNewsReportsKeepTheAddressTheCrawlerUsed() throws IOException {
        var un = new ObjectMapper().readValue(Path.of("configs/feeds/paused/un-news.json").toFile(), FeedSource.class);
        String report = "https://news.un.org/en/story/2026/12/1";
        assertEquals(report, un.articleUrl("https://news.un.org/feed/view/en/story/2026/12/1"));
        assertEquals(report, un.articleUrl(report));
        assertFalse(un.excludes(report));
        assertTrue(un.excludes("https://news.un.org/en/audio/2026/12/1"));
    }
}
