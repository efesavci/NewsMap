package feeds;

import static org.junit.jupiter.api.Assertions.*;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import crawler.Crawler.CrawlStats;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.DriverManager;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** Breaks one feed in the ways publishers do, over several runs, and checks that nothing is lost afterwards. */
class FeedReliabilityTest {
    private static final int TIMEOUT_MS = 400;

    /** How the local publisher answers a request for its feed. */
    private interface Answer { void send(HttpExchange exchange) throws Exception; }

    @TempDir Path folder;
    private HttpServer server;
    private volatile Answer feed;
    private volatile Answer robots;
    private final List<String> requests = new CopyOnWriteArrayList<>();
    private final List<String> validators = new CopyOnWriteArrayList<>();

    @BeforeEach void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newCachedThreadPool(task -> {
            Thread thread = new Thread(task);
            thread.setDaemon(true);
            return thread;
        }));
        server.createContext("/", exchange -> {
            String path = exchange.getRequestURI().getPath();
            requests.add(path);
            try (exchange) {
                if (path.equals("/feed")) validators.add(String.valueOf(exchange.getRequestHeaders().getFirst("If-None-Match")));
                (path.equals("/feed") ? feed : robots).send(exchange);
            } catch (IOException e) {
                throw e;
            } catch (Exception e) {
                throw new IOException(e);
            }
        });
        server.start();
        robots = exchange -> exchange.sendResponseHeaders(404, -1);
    }

    @AfterEach void stop() { server.stop(0); }

    private CrawlStats run() {
        String base = "http://localhost:" + server.getAddress().getPort();
        return new FeedIngest(List.of(new FeedSource("localhost", List.of(base + "/feed"), null, null)),
                folder.resolve("ledger.db"), folder.resolve("articles"), 100, TIMEOUT_MS, 0).run().sources().getFirst();
    }

    private FeedStateStore.State state() {
        return new FeedStateStore(folder.resolve("ledger.db")).get("http://localhost:" + server.getAddress().getPort() + "/feed");
    }

    /** Moves the clock past the wait, as the next runs would. */
    private void waitOver() throws Exception {
        try (var connection = DriverManager.getConnection("jdbc:sqlite:" + folder.resolve("ledger.db"));
             var statement = connection.createStatement()) {
            statement.executeUpdate("UPDATE feed_state SET retry_at = '1970-01-01T00:00:00Z'");
        }
    }

    private static String rss(String... slugs) {
        String time = DateTimeFormatter.RFC_1123_DATE_TIME.format(Instant.now().minusSeconds(60).atZone(ZoneOffset.UTC));
        var xml = new StringBuilder("<?xml version=\"1.0\"?><rss><channel><title>News</title>");
        for (String slug : slugs) {
            xml.append("<item><title>").append(slug).append("</title><link>https://localhost/news/").append(slug)
                    .append("</link><description>Text of ").append(slug).append("</description><pubDate>").append(time)
                    .append("</pubDate></item>");
        }
        return xml.append("</channel></rss>").toString();
    }

    private static Answer page(String etag, String... slugs) {
        return exchange -> {
            exchange.getResponseHeaders().set("ETag", etag);
            if (etag.equals(exchange.getRequestHeaders().getFirst("If-None-Match"))) {
                exchange.sendResponseHeaders(304, -1);
                return;
            }
            byte[] body = rss(slugs).getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
        };
    }

    private static Answer status(int status, String retryAfter) {
        return exchange -> {
            if (retryAfter != null) exchange.getResponseHeaders().set("Retry-After", retryAfter);
            exchange.sendResponseHeaders(status, -1);
        };
    }

    @Test void aSilentServerTimesOutAndTheFeedRecovers() throws Exception {
        feed = page("\"1\"", "one");
        assertEquals(1, run().fetched());

        feed = exchange -> Thread.sleep(TIMEOUT_MS * 3L);
        long started = System.nanoTime();
        CrawlStats broken = run();
        assertTrue(Duration.ofNanos(System.nanoTime() - started).toMillis() < TIMEOUT_MS * 5L, "the wait has a limit");
        // Java's HTTP client reports a timeout in its own type, which is counted as a network error. Both wait the same.
        assertTrue(broken.reasons().equals(Map.of("feed_timeout", 1)) || broken.reasons().equals(Map.of("feed_network_error", 1)),
                broken.reasons().toString());
        assertEquals("\"1\"", state().etag(), "a failure keeps the validators");

        waitOver();
        feed = page("\"2\"", "three", "two", "one");
        CrawlStats recovered = run();
        assertEquals(List.of(2, 1), List.of(recovered.fetched(), recovered.skippedKnown()));
        assertEquals(0, state().failures());
    }

    @Test void aConnectionCutMidFeedSavesNothingAndIsReadAgain() throws Exception {
        feed = exchange -> {
            byte[] body = rss("one", "two").getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("ETag", "\"cut\"");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body, 0, body.length / 2);
            exchange.getResponseBody().flush();
        };
        CrawlStats cut = run();
        assertEquals(List.of(0, 1), List.of(cut.fetched(), cut.failed()));
        assertNull(state().etag(), "half a feed must not count as read");

        waitOver();
        feed = page("\"cut\"", "one", "two");
        assertEquals(2, run().fetched());
    }

    @Test void anUnchangedFeedClearsAnEarlierFailure() throws Exception {
        feed = page("\"1\"", "one");
        run();
        feed = status(503, null);
        run();
        assertEquals(1, state().failures());
        waitOver();
        feed = page("\"1\"", "one");
        assertEquals(Map.of("feed_not_modified", 1), run().reasons());
        assertEquals(List.of("null", "\"1\"", "\"1\""), validators);
        assertEquals(0, state().failures());
    }

    @Test void aRateLimitedFeedIsLeftAloneForAsLongAsItAsks() {
        feed = status(429, "7200");
        assertEquals(Map.of("feed_http_429", 1), run().reasons());
        int asked = requests.size();
        for (int i = 0; i < 3; i++) assertEquals(Map.of("feed_waiting_retry", 1), run().reasons());
        assertEquals(asked, requests.size(), "not even robots.txt is asked while waiting");
        assertTrue(state().retryAt().isAfter(Instant.now().plus(Duration.ofMinutes(115))));
    }

    @Test void repeatedFailuresWaitLongerEachTime() throws Exception {
        feed = status(503, null);
        Duration last = Duration.ZERO;
        for (int i = 0; i < 4; i++) {
            Instant asked = Instant.now();
            run();
            Duration wait = Duration.between(asked, state().retryAt());
            assertTrue(wait.compareTo(last) > 0, "wait " + (i + 1) + " was " + wait);
            last = wait;
            waitOver();
        }
        assertEquals(4, state().failures());
    }

    @Test void aBrokenRobotsFileStopsTheFeedUntilItWorksAgain() throws Exception {
        feed = page("\"1\"", "one");
        robots = status(500, null);
        assertEquals(Map.of("feed_http_500", 1), run().reasons());
        assertFalse(requests.contains("/feed"));
        waitOver();
        robots = status(404, null);
        assertEquals(1, run().fetched());
    }
}
