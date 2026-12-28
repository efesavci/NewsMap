package crawler;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import crawlercommons.robots.SimpleRobotRules;
import global.Constants.FileFormat;
import java.io.File;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import storage.SiteConfig;

/**
 * Runs the whole crawler against a local copy of the situations logged on the Mac between 19 July and
 * 28 December 2026. The addresses and failures are the logged ones. The page markup is synthetic: it is written
 * to fit the configured selectors, because neither publisher's pages were fetched for this work.
 */
class CrawlReplayTest {
    private static final String OTHER_HOST = "localhost";
    private static final LocalDate TODAY = LocalDate.now(ZoneOffset.UTC);
    private static final String COMPACT = TODAY.format(DateTimeFormatter.BASIC_ISO_DATE);
    private static final String SLASHED = TODAY.getYear() + "/" + TODAY.getMonthValue() + "/" + TODAY.getDayOfMonth();

    @TempDir
    Path folder;

    private HttpServer server;
    private final Map<String, String> pages = new HashMap<>();
    private final Map<String, Integer> errors = new HashMap<>();
    private final Map<String, String> redirects = new HashMap<>();
    private final List<String> requests = new CopyOnWriteArrayList<>();
    private final List<File> batches = new ArrayList<>();

    @BeforeEach
    void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", this::answer);
        server.start();
    }

    @AfterEach
    void stop() {
        server.stop(0);
        batches.forEach(File::delete);
    }

    private void answer(HttpExchange exchange) throws IOException {
        String path = exchange.getRequestURI().toString();
        requests.add(path);
        byte[] body = pages.getOrDefault(path, "").getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "text/html; charset=utf-8");
        int status = pages.containsKey(path) ? 200 : 404;
        if (errors.containsKey(path)) status = errors.get(path);
        if (redirects.containsKey(path)) {
            status = 302;
            exchange.getResponseHeaders().set("Location", redirects.get(path));
        }
        exchange.sendResponseHeaders(status, body.length == 0 ? -1 : body.length);
        if (body.length > 0) exchange.getResponseBody().write(body);
        exchange.close();
    }

    private String otherSite(String path) {
        return "http://" + OTHER_HOST + ":" + server.getAddress().getPort() + path;
    }

    private Crawler.CrawlStats crawl(String config, String start, CrawlLedger ledger) throws Exception {
        ObjectMapper mapper = new ObjectMapper();
        ObjectNode json = (ObjectNode) mapper.readTree(new File("configs/newsConfigs/" + config + ".json"));
        json.put("baseUrl", "http://127.0.0.1:" + server.getAddress().getPort() + start);
        SiteConfig site = mapper.treeToValue(json, SiteConfig.class)
                .withRules(new SimpleRobotRules(SimpleRobotRules.RobotRulesMode.ALLOW_ALL));
        Instant now = Instant.now();
        batches.add(CrawlerUtils.createBatchFile(site, ".jsonl", now, true));
        return new Crawler(site, 100, FileFormat.JSONL, true, now, ledger, 0).crawl();
    }

    private String savedArticles() throws IOException {
        StringBuilder all = new StringBuilder();
        for (File batch : batches) if (batch.exists()) all.append(java.nio.file.Files.readString(batch.toPath()));
        return all.toString();
    }

    private static String link(String href) {
        return "<a href=\"" + href + "\">Story</a>";
    }

    private void france24() {
        String story = "/en/europe/" + COMPACT + "-ministers-reach-agreement";
        String accented = "/en/live-news/" + COMPACT + "-el-ni%C3%B1o-floods";
        pages.put("/en/", link(story) + link(accented)
                + link("/en/video/" + COMPACT + "-nvidia-scandal")
                + link("/en/video/" + COMPACT + "-inside-the-student-movement")
                + link("/en/video/" + COMPACT + "-south-america-is-grappling-with-el-ni%C3%B1o")
                + link("/en/europe/" + COMPACT + "-in-pictures-santa-claus-pops-up")
                + link("/en/sponsored-content/20230911-interview")
                + link("/en/europe/" + COMPACT + "-page-without-text"));
        pages.put(story, """
                <h1>Ministers reach agreement</h1><div class="t-content__body">
                <p>Ministers reached an agreement on Monday.</p><p>Read more Earlier talks failed</p>
                <p>They will read more of the draft next week.</p>
                <p>(FRANCE 24 with AFP)</p><p>© 2026 AFP</p></div>""");
        pages.put(accented, "<h1>Floods</h1><div class='t-content__body'><p>Rivers rose overnight.</p></div>");
        for (String empty : List.of("/en/video/" + COMPACT + "-nvidia-scandal",
                "/en/video/" + COMPACT + "-inside-the-student-movement",
                "/en/europe/" + COMPACT + "-in-pictures-santa-claus-pops-up",
                "/en/europe/" + COMPACT + "-page-without-text")) pages.put(empty, "<h1>Title only</h1>");
    }

    private void alJazeera() {
        String card = "<a class='u-clickable-card__link article-card__link' href='%s'>Story</a>";
        StringBuilder menu = new StringBuilder("<ul class='menu__submenu'>");
        for (String href : List.of("/africa/", "/investigations/", "/sitemap", "/schedule",
                otherSite("/studies/en/"), otherSite("/careers/"), otherSite("/balkans/"))) {
            menu.append("<li data-testid='sub-menu-item'><a href='").append(href).append("'>Menu</a></li>");
        }
        String story = "/news/" + SLASHED + "/ceasefire-talks-resume";
        String liveBlog = "/news/liveblog/" + SLASHED + "/live-updates";
        pages.put("/", menu + "</ul>" + card.formatted(story) + card.formatted(liveBlog)
                + card.formatted("/news/2026/9/4/old-story"));
        pages.put("/africa/", card.formatted(story));
        pages.put(story, "<h1>Talks resume</h1><div class='wysiwyg wysiwyg--all-content'><p>Talks resumed.</p></div>");
        pages.put(liveBlog, "<h1>Live</h1>");
        pages.put("/news/2026/9/4/old-story", pages.get(story));
        redirects.put("/investigations/", "/investigations/?'%22efx");
        redirects.put("/investigations/?'%22efx", "/investigations/?'%22efx");
        errors.put("/studies/en/", 403);
        errors.put("/careers/", 403);
        pages.put("/balkans/", card.formatted("/news/" + SLASHED + "/vijesti"));
        pages.put("/news/" + SLASHED + "/vijesti", pages.get(story).replace("Talks", "Razgovori"));
    }

    @Test
    void france24AsksOnceForPagesWithoutTextAndSkipsVideoPhotoAndSponsoredPages() throws Exception {
        france24();
        CrawlLedger ledger = new CrawlLedger(folder.resolve("ledger.db"));
        Crawler.CrawlStats first = crawl("france24", "/en/", ledger);
        assertEquals(2, first.fetched());
        assertEquals(1, first.empty());
        assertEquals(0, first.failed());
        assertEquals(Map.of("link_excluded", 5, "empty_body", 1), first.reasons());
        assertTrue(savedArticles().contains(
                "Ministers reached an agreement on Monday. They will read more of the draft next week.\""));
        assertTrue(requests.contains("/en/live-news/" + COMPACT + "-el-ni%C3%B1o-floods"), requests.toString());

        for (int run = 2; run <= 12; run++) {
            Crawler.CrawlStats later = crawl("france24", "/en/", ledger);
            assertEquals(0, later.empty());
            assertEquals(1, later.reasons().get("link_waiting_retry"));
        }
        assertEquals(12 + 3, requests.size(), "12 start pages, 2 reports, 1 page without text");
    }

    @Test
    void alJazeeraStaysOnItsOwnHostAndStopsAtALoop() throws Exception {
        alJazeera();
        CrawlLedger ledger = new CrawlLedger(folder.resolve("ledger.db"));
        Crawler.CrawlStats first = crawl("paused/aljazeera", "/", ledger);
        assertEquals(1, first.fetched());
        assertEquals(0, first.empty() + first.failed());
        assertEquals(3, first.reasons().get("section_link_off_site"));
        assertEquals(3, first.reasons().get("section_link_excluded"));
        for (int run = 2; run <= 12; run++) assertEquals(0, crawl("paused/aljazeera", "/", ledger).failed());
        assertEquals(12 + 12 + 1, requests.size(), "12 start pages, 12 section pages, 1 report");
        assertFalse(savedArticles().contains("Razgovori"));
    }

    @Test
    void aLoopingArticleFailsAfterTwoRequestsAndIsNotRetriedAtOnce() throws Exception {
        String loop = "/en/europe/" + COMPACT + "-loop";
        pages.put("/en/", link(loop));
        redirects.put(loop, loop + "?again");
        redirects.put(loop + "?again", loop);
        CrawlLedger ledger = new CrawlLedger(folder.resolve("ledger.db"));
        assertEquals(Map.of("redirect_loop", 1), crawl("france24", "/en/", ledger).reasons());
        assertEquals(3, requests.size());
        assertEquals(Map.of("link_waiting_retry", 1), crawl("france24", "/en/", ledger).reasons());
    }

    @Test
    void redirectsOffTheSiteAreNotFollowed() throws Exception {
        String moved = "/en/europe/" + COMPACT + "-moved";
        pages.put("/en/", link(moved));
        redirects.put(moved, otherSite("/elsewhere"));
        Crawler.CrawlStats stats = crawl("france24", "/en/", new CrawlLedger(folder.resolve("ledger.db")));
        assertEquals(Map.of("redirect_off_site", 1), stats.reasons());
        assertFalse(requests.contains("/elsewhere"));
    }

    @Test
    void aSiteThatKeepsRefusingIsLeftAloneForTheRun() throws Exception {
        for (int status : List.of(403, 429)) {
            requests.clear();
            StringBuilder home = new StringBuilder();
            for (int i = 0; i < 8; i++) {
                String path = "/en/europe/" + COMPACT + "-refused-" + status + "-" + i;
                home.append(link(path));
                errors.put(path, status);
            }
            pages.put("/en/", home.toString());
            Crawler.CrawlStats stats = crawl("france24", "/en/", new CrawlLedger(folder.resolve(status + ".db")));
            int tried = status == 429 ? 1 : 5;
            assertEquals(1 + tried, requests.size());
            assertEquals(Map.of("http_" + status, tried, "stopped_refused", 1), stats.reasons());
        }
    }
}
