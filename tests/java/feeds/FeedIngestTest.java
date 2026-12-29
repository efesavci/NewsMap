package feeds;

import static org.junit.jupiter.api.Assertions.*;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import crawler.CrawlLedger;
import crawler.Crawler.CrawlStats;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.SocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import org.jsoup.Jsoup;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** Runs the whole feed path against a local publisher, with the connections it opens recorded. */
class FeedIngestTest {
    private static final Instant NOW = Instant.now();

    @TempDir Path folder;

    private HttpServer server;
    private ProxySelector originalProxies;
    /** Every address the program tried to reach on any host, seen before the connection opens. */
    private final List<String> connections = new CopyOnWriteArrayList<>();
    private final List<HttpExchange> requests = new CopyOnWriteArrayList<>();
    private final Map<String, String> pages = new HashMap<>();
    private final Map<String, Integer> statuses = new HashMap<>();
    private final Map<String, String> responseHeaders = new HashMap<>();
    private String etag = "\"v1\"";

    @BeforeEach
    void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", this::answer);
        server.start();
        originalProxies = ProxySelector.getDefault();
        ProxySelector.setDefault(new ProxySelector() {
            @Override public List<Proxy> select(URI uri) {
                connections.add(uri.toString());
                return List.of(Proxy.NO_PROXY);
            }
            @Override public void connectFailed(URI uri, SocketAddress address, IOException e) {}
        });
        pages.put("/robots.txt", "User-agent: *\nDisallow: /private/\n");
    }

    @AfterEach
    void stop() {
        System.clearProperty("jsoup.useHttpClient");
        ProxySelector.setDefault(originalProxies);
        server.stop(0);
    }

    private void answer(HttpExchange exchange) throws IOException {
        requests.add(exchange);
        String path = exchange.getRequestURI().toString();
        byte[] body = pages.getOrDefault(path, "").getBytes(StandardCharsets.UTF_8);
        int status = statuses.getOrDefault(path, pages.containsKey(path) ? 200 : 404);
        if (path.startsWith("/feed")) {
            responseHeaders.forEach((name, value) -> exchange.getResponseHeaders().set(name, value));
            if (status == 200) {
                exchange.getResponseHeaders().set("ETag", etag);
                exchange.getResponseHeaders().set("Last-Modified", "Sun, 27 Dec 2026 10:00:00 GMT");
                if (etag.equals(exchange.getRequestHeaders().getFirst("If-None-Match"))) status = 304;
            }
        }
        exchange.sendResponseHeaders(status, status == 304 || body.length == 0 ? -1 : body.length);
        if (status != 304 && body.length > 0) exchange.getResponseBody().write(body);
        exchange.close();
    }

    private String base() {
        return "http://localhost:" + server.getAddress().getPort();
    }

    private CrawlStats run(int limit, String... feeds) {
        var source = new FeedSource("localhost", List.of(feeds).stream().map(feed -> base() + feed).toList(),
                List.of("^/video/"), List.of("Paid content"), List.of("(?i)\\bAFP\\b"), List.of("(?i)partner post"),
                new FeedSource.Licence("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"), null);
        return new FeedIngest(List.of(source), folder.resolve("ledger.db"), folder.resolve("articles"), limit, 2_000, 0)
                .run().sources().getFirst();
    }

    private List<JsonNode> articles() throws IOException {
        List<JsonNode> articles = new ArrayList<>();
        if (!Files.isDirectory(folder.resolve("articles"))) return articles;
        try (var files = Files.list(folder.resolve("articles"))) {
            for (Path file : files.sorted().toList()) {
                for (String line : Files.readAllLines(file)) articles.add(new ObjectMapper().readTree(line));
            }
        }
        return articles;
    }

    private long feedRequests() {
        return requests.stream().filter(r -> r.getRequestURI().getPath().startsWith("/feed")).count();
    }

    private void retryNow() throws Exception {
        try (var connection = java.sql.DriverManager.getConnection("jdbc:sqlite:" + folder.resolve("ledger.db"));
             var statement = connection.createStatement()) {
            statement.executeUpdate("UPDATE feed_state SET retry_at = '1970-01-01T00:00:00Z'");
        }
    }

    private static String item(String path, String title, String text, Instant published) {
        return "<item><title>" + title + "</title><link>https://localhost" + path + "</link><description>" + text
                + "</description><pubDate>" + DateTimeFormatter.RFC_1123_DATE_TIME.format(published.atZone(ZoneOffset.UTC))
                + "</pubDate></item>";
    }

    private static String rss(String... items) {
        return "<?xml version=\"1.0\"?><rss><channel>" + String.join("", items) + "</channel></rss>";
    }

    @Test void neverRequestsAnArticlePage() throws Exception {
        // jsoup's default client bypasses the recorder. Its other client, and any that uses system proxies, does not.
        System.setProperty("jsoup.useHttpClient", "false");
        String base = base();
        pages.put("/feed/rss", rss(item("/news/one", "One", "Text one", NOW), item("/news/two", "Two", "Two", NOW),
                item("/news/three", "Three", "&lt;p&gt;&lt;img src=\"" + base + "/image.jpg\"/&gt;Text&lt;/p&gt;", NOW)));
        pages.put("/feed/atom", "<feed><entry><title>Four</title><link href=\"https://localhost/news/four\"/>"
                + "<content type=\"html\" src=\"" + base + "/news/four\"/></entry></feed>");
        // Two feeds that would lead to a page if redirects were followed.
        pages.put("/news/one", "<html>page</html>");
        statuses.put("/feed/moved", 302);
        responseHeaders.put("Location", "/news/one");
        for (int i = 0; i < 3; i++) {
            etag = "\"v" + i + "\"";
            run(100, "/feed/rss", "/feed/atom", "/feed/moved");
            retryNow();
        }

        assertEquals(4, articles().size());
        assertEquals(List.of("/feed/atom", "/feed/moved", "/feed/rss", "/robots.txt"),
                requests.stream().map(r -> r.getRequestURI().toString()).distinct().sorted().toList());
        var allowed = List.of(base + "/robots.txt", base + "/feed/rss", base + "/feed/atom", base + "/feed/moved");
        var web = connections.stream().filter(address -> address.startsWith("http")).toList();
        assertEquals(12, web.size(), "three runs of robots.txt and three feeds");
        assertTrue(allowed.containsAll(web), web.toString());
        // Raw sockets show as socket://host:port. Only this server may appear.
        assertTrue(connections.stream().filter(a -> !a.startsWith("http"))
                .allMatch(a -> a.equals("socket://localhost:" + server.getAddress().getPort())), connections.toString());

        // The recorder does notice a page request, on this host and on the publisher's own.
        assertThrows(IOException.class, () -> Jsoup.connect("https://localhost/news/one").timeout(500).get());
        assertTrue(connections.contains("https://localhost/news/one"), connections.toString());
    }

    @Test void fetcherRefusesEveryAddressThatIsNotAConfiguredFeed() {
        var source = new FeedSource("localhost", List.of(base() + "/feed"), null, null, null, null, null, null);
        var fetcher = new FeedFetcher(List.of(source), 1_000, 0);
        assertThrows(IllegalArgumentException.class, () -> fetcher.fetch(base() + "/news/one", FeedStateStore.State.NEW));
        assertTrue(requests.isEmpty());
    }

    @Test void savesTheSameRecordAsThePageCrawler() throws Exception {
        Instant published = NOW.minus(Duration.ofHours(3)).truncatedTo(java.time.temporal.ChronoUnit.SECONDS);
        pages.put("/feed", rss(item("/news/one?utm_source=rss", "One", "&lt;p&gt;Text &amp;amp; more&lt;/p&gt;", published)
                        .replace("</item>", "<dc:creator><![CDATA[Ana Ruiz]]></dc:creator></item>"),
                item("/news/bare", "Bare headline", "", NOW.plus(Duration.ofDays(2)))));
        CrawlStats stats = run(100, "/feed");

        assertEquals(2, stats.fetched());
        assertEquals(Map.of("headline_only", 1), stats.reasons());
        JsonNode one = articles().getFirst();
        String url = "https://localhost/news/one";
        assertEquals(url, one.path("url").asText());
        assertEquals(org.apache.commons.codec.digest.DigestUtils.sha256Hex(url), one.path("id").asText());
        assertEquals("Text & more", one.path("body").asText());
        assertEquals("localhost", one.path("source").asText());
        assertEquals(global.Constants.timeStampFormatter.format(published), one.path("publishTime").asText());
        assertEquals("Ana Ruiz", one.path("author").asText());
        JsonNode bare = articles().get(1);
        assertFalse(bare.has("author"));
        assertEquals("Bare headline", bare.path("body").asText());
        assertEquals(bare.path("crawledAt").asText(), bare.path("publishTime").asText(), "a future time is not believed");
    }

    @Test void namesAreNotStoredWithoutALicenceThatNeedsThem() throws Exception {
        pages.put("/feed", rss(item("/news/one", "One", "Text", NOW).replace("</item>", "<dc:creator>Ana Ruiz</dc:creator></item>")));
        var source = new FeedSource("localhost", List.of(base() + "/feed"), null, null, null, null, null, null);
        new FeedIngest(List.of(source), folder.resolve("ledger.db"), folder.resolve("articles"), 10, 2_000, 0).run();
        assertFalse(articles().getFirst().has("author"));
    }

    @Test void sendsValidatorsAndSavesNothingWhenUnchanged() throws Exception {
        pages.put("/feed", rss(item("/news/one", "One", "Text", NOW)));
        run(100, "/feed");
        assertNull(requests.getLast().getRequestHeaders().getFirst("If-None-Match"));

        CrawlStats second = run(100, "/feed");
        assertEquals("\"v1\"", requests.getLast().getRequestHeaders().getFirst("If-None-Match"));
        assertEquals("Sun, 27 Dec 2026 10:00:00 GMT", requests.getLast().getRequestHeaders().getFirst("If-Modified-Since"));
        assertEquals(Map.of("feed_not_modified", 1), second.reasons());
        assertEquals(0, second.failed());

        // A changed feed is read again, and only the new report is saved.
        etag = "\"v2\"";
        pages.put("/feed", rss(item("/news/two", "Two", "Text", NOW), item("/news/one", "One, updated", "Text", NOW)));
        CrawlStats third = run(100, "/feed");
        assertEquals(List.of(1, 1), List.of(third.fetched(), third.skippedKnown()));
        assertEquals(2, articles().size());
    }

    @Test void skipsReportsAlreadySavedByTheCrawlerOldAndExcludedOnes() throws Exception {
        String known = "https://localhost/news/known";
        new CrawlLedger(folder.resolve("ledger.db")).record(new storage.Article("id", known, "Known", "Text", "localhost", "", ""));
        pages.put("/feed/a", rss(item("/news/known", "Known", "Text", NOW), item("/news/one", "One", "Text", NOW),
                item("/news/old", "Old", "Text", NOW.minus(Duration.ofDays(8))), item("/video/x", "Video", "Text", NOW),
                item("/news/ad", "Ad", "Text", NOW).replace("</item>", "<category>News</category><category><![CDATA[paid content]]></category></item>"),
                item("/news/wire", "Wire", "Text", NOW).replace("</item>", "<dc:creator><![CDATA[AFP]]></dc:creator></item>"),
                item("/news/partner", "Partner", "Example partner post from Another Outlet", NOW)));
        pages.put("/feed/b", rss(item("/news/one#top", "One", "Text", NOW)));
        CrawlStats stats = run(100, "/feed/a", "/feed/b");
        assertEquals(List.of(3, 1, 2), List.of(stats.candidates(), stats.fetched(), stats.skippedKnown()));
        assertEquals(Map.of("link_old", 1, "link_excluded", 1, "category_excluded", 1, "author_excluded", 1, "text_excluded", 1), stats.reasons());
        assertEquals(1, articles().size());
    }

    @Test void reportsOverTheLimitArriveNextRunEvenIfTheFeedIsUnchanged() throws Exception {
        pages.put("/feed", rss(item("/news/1", "1", "Text", NOW), item("/news/2", "2", "Text", NOW), item("/news/3", "3", "Text", NOW)));
        assertEquals(2, run(2, "/feed").fetched());
        assertEquals(1, run(2, "/feed").fetched());
        assertEquals(1, run(2, "/feed").reasons().get("feed_not_modified"));
        assertEquals(3, articles().size());
    }

    @Test void aFeedCutOffAtTheEntryLimitIsReadWholeAgain() throws Exception {
        for (int size : new int[] {1_001, 1_000}) {
            etag = "\"" + size + "\"";
            pages.put("/feed", rss(java.util.stream.IntStream.range(0, size)
                    .mapToObj(i -> item("/news/" + i, "Report " + i, "Text", NOW)).toArray(String[]::new)));
            CrawlStats stats = run(2_000, "/feed");
            assertEquals(1_000, stats.candidates());
            assertEquals(size > 1_000 ? 1 : null, stats.reasons().get("feed_too_long"));
            var state = new FeedStateStore(folder.resolve("ledger.db")).get(base() + "/feed");
            assertEquals(size > 1_000 ? null : etag, state.etag());
        }
    }

    @Test void aFailedSaveIsTriedAgain() throws Exception {
        pages.put("/feed", rss(item("/news/one", "One", "Text", NOW)));
        Files.writeString(folder.resolve("articles"), "a file where the folder should be");
        assertEquals(Map.of("io_error", 1), run(100, "/feed").reasons());
        Files.delete(folder.resolve("articles"));
        assertEquals(1, run(100, "/feed").fetched());
    }

    @Test void aFailingFeedIsLeftAloneWithoutStoppingTheOthers() throws Exception {
        pages.put("/feed/good", rss(item("/news/one", "One", "Text", NOW)));
        statuses.put("/feed/bad", 503);
        CrawlStats first = run(100, "/feed/bad", "/feed/good");
        assertEquals(List.of(1, 1), List.of(first.failed(), first.fetched()));
        assertEquals(1, first.reasons().get("feed_http_503"));

        long before = feedRequests();
        CrawlStats second = run(100, "/feed/bad", "/feed/good");
        assertEquals(1, second.reasons().get("feed_waiting_retry"));
        assertEquals(before + 1, feedRequests(), "only the good feed is asked");

        retryNow();
        statuses.remove("/feed/bad");
        pages.put("/feed/bad", rss(item("/news/two", "Two", "Text", NOW)));
        assertEquals(1, run(100, "/feed/bad", "/feed/good").fetched());
        assertEquals(0, new FeedStateStore(folder.resolve("ledger.db")).get(base() + "/feed/bad").failures());
    }

    @Test void obeysRobotsAndRejectsPagesPosingAsFeeds() {
        pages.put("/robots.txt", "User-agent: *\nDisallow: /feed/private\n");
        pages.put("/feed/private", rss(item("/news/one", "One", "Text", NOW)));
        pages.put("/feed/html", "<html><body>Please accept cookies</body></html>");
        CrawlStats stats = run(100, "/feed/private", "/feed/html");
        assertEquals(Map.of("feed_robots_disallowed", 1, "feed_not_a_feed", 1), stats.reasons());
        assertEquals(1, feedRequests());
    }

    @Test void waitsForTheSitesCrawlDelay() throws Exception {
        pages.put("/robots.txt", "User-agent: *\nCrawl-delay: 1\n");
        pages.put("/feed", rss(item("/news/one", "One", "Text", NOW)));
        long started = System.nanoTime();
        assertEquals(1, run(100, "/feed").fetched());
        assertTrue(System.nanoTime() - started >= 900_000_000L);
    }

    @Test void backoffGrowsAndRespectsRetryAfter() {
        assertEquals(List.of(25L, 50L, 100L, 1440L), List.of(1, 2, 3, 40).stream()
                .map(n -> FeedStateStore.retryDelay("http_503", n).toMinutes()).toList());
        assertEquals(List.of(6L, 24L, 96L, 168L), List.of(1, 2, 3, 40).stream()
                .map(n -> FeedStateStore.retryDelay("http_403", n).toHours()).toList());

        Instant now = Instant.parse("2026-12-28T10:00:00Z");
        assertEquals(Duration.ofHours(2), FeedFetcher.retryAfter("7200", now));
        assertEquals(Duration.ofHours(1), FeedFetcher.retryAfter("Mon, 28 Dec 2026 11:00:00 GMT", now));
        assertEquals(Duration.ofDays(7), FeedFetcher.retryAfter("999999999", now));
        assertNull(FeedFetcher.retryAfter("soon", now));

        var store = new FeedStateStore(folder.resolve("state.db"));
        store.failed("feed", "http_429", Duration.ofHours(2), now);
        assertEquals(now.plus(Duration.ofHours(2)), store.get("feed").retryAt());
    }

    @Test void decodesTheEncodingTheFeedDeclares() {
        byte[] latin = "<?xml version=\"1.0\" encoding=\"ISO-8859-1\"?><rss>é</rss>".getBytes(StandardCharsets.ISO_8859_1);
        assertTrue(FeedFetcher.decode(latin, null).contains("é"));
        assertTrue(FeedFetcher.decode("\uFEFF<rss>é</rss>".getBytes(StandardCharsets.UTF_8), null).startsWith("<rss>é"));
    }
}
