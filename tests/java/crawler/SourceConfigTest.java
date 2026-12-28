package crawler;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.junit.jupiter.api.Test;
import storage.SiteConfig;

/** Markup copied from live pages on 2026-12-27, with the text shortened. */
class SourceConfigTest {
    private static SiteConfig config(String name) throws Exception {
        return new ObjectMapper().readValue(new File("configs/newsConfigs/" + name + ".json"), SiteConfig.class);
    }

    private static Document page(SiteConfig config, String html) {
        return Jsoup.parse(html, config.baseUrl());
    }

    private static List<String> links(Document doc, List<String> selectors) {
        return selectors.stream().flatMap(s -> doc.select(s).stream()).map(a -> a.attr("href")).toList();
    }

    @Test
    void pausedSourcesAreNotAmongTheCrawledConfigs() {
        List<String> crawled = List.of(new File("configs/newsConfigs").list((dir, name) -> name.endsWith(".json")));
        for (String paused : List.of("aljazeera.json", "ap.json", "bbc.json", "dw.json")) assertFalse(crawled.contains(paused), paused);
        assertTrue(crawled.contains("cnn.json"));
    }

    @Test
    void cnnFindsDatedArticlesAndSections() throws Exception {
        SiteConfig cnn = config("cnn");
        Document doc = page(cnn, """
                <a href="https://edition.cnn.com/world" class="subnav__section-link"></a>
                <a href="https://edition.cnn.com/politics" class="subnav__section-link"></a>
                <a href="https://edition.cnn.com/travel" class="subnav__section-link"></a>
                <a href="/2026/12/27/europe/missile-intl" data-link-type="article"></a>
                <a href="https://edition.cnn.com/2026/01/01/health/habits" data-link-type="card"></a>
                <a href="/2026/12/27/world/video/clip" data-link-type="article"></a>
                <a href="/2026/12/27/world/gallery/photos" data-link-type="article"></a>
                <a href="/interactive/2026/12/world/map" data-link-type="article"></a>
                """);
        assertEquals(List.of("/2026/12/27/europe/missile-intl",
                "https://edition.cnn.com/2026/01/01/health/habits"), links(doc, cnn.articleSelectors()));
        assertEquals(List.of("https://edition.cnn.com/world", "https://edition.cnn.com/politics"),
                links(doc, cnn.topicSelectors()));
    }

    @Test
    void cnnReadsPublishTimeNotUpdateTime() throws Exception {
        SiteConfig cnn = config("cnn");
        Document doc = page(cnn, """
                <head><meta property="article:published_time" content="2026-12-27T17:06:55.384Z">
                <meta property="article:modified_time" content="2026-12-27T18:21:18.102Z"></head>
                <body><time datetime="2026-12-27T18:21:18.102Z"></time></body>
                """);
        assertEquals(Instant.parse("2026-12-27T17:06:55.384Z"), CrawlerUtils.findPublishedAt(doc, cnn.articleTime()));
    }

    @Test
    void dwReadsPublishTimeAndSkipsSitePages() throws Exception {
        SiteConfig dw = config("paused/dw");
        Document doc = page(dw, """
                <head><meta data-rh="true" content="2026-12-27T17:38:09.018Z" name="date"></head>
                <body><span class="publication"><time aria-hidden="true">12/27/2026</time></span>
                <a href="/en/some-story/a-80301714"></a>
                <a href="/en/legal-notice/a-63500643"></a>
                <a href="/en/european-union-general-data-protection-regulation-gdpr-valid-may-25-2018/a-63500655"></a>
                <a href="/en/accessibility-statement/a-53922576"></a></body>
                """);
        assertEquals(Instant.parse("2026-12-27T17:38:09.018Z"), CrawlerUtils.findPublishedAt(doc, dw.articleTime()));
        assertEquals(List.of("/en/some-story/a-80301714"), links(doc, dw.articleSelectors()));
    }

    @Test
    void euronewsReadsNewsAndCultureLayouts() throws Exception {
        SiteConfig euronews = config("euronews");
        for (String extra : List.of("", "c-article-content--culture ")) {
            Document doc = page(euronews, """
                    <a class="c-navigation-bar__link" href="/news/europe"></a>
                    <h1 class="c-article-redesign-title">Title</h1>
                    <div class="c-article-publication-date" data-timestamp="1798403934"></div>
                    <div class="c-article-content %sjs-article-content"><p>Body</p></div>
                    """.formatted(extra));
            assertEquals("Title", doc.select(euronews.articleTitle()).text());
            assertEquals("Body", doc.select(euronews.articleBody()).text());
            assertEquals(Instant.ofEpochSecond(1798403934),
                    CrawlerUtils.findPublishedAt(doc, euronews.articleTime()));
            assertEquals(List.of("/news/europe"), links(doc, euronews.topicSelectors()));
        }
    }

    @Test
    void bbcReadsPublishTimeNotUpdateTime() throws Exception {
        SiteConfig bbc = config("paused/bbc");
        Document doc = page(bbc, """
                <head><meta name="cXenseParse:publishtime" content="2026-12-26T21:38:10.739Z"></head>
                <body><time datetime="2026-12-27T17:51:10.384Z"></time></body>
                """);
        assertEquals(Instant.parse("2026-12-26T21:38:10.739Z"), CrawlerUtils.findPublishedAt(doc, bbc.articleTime()));
    }

    @Test
    void oldLinksAreRecognisedFromTheUrlDate() {
        LocalDate today = LocalDate.of(2026, 12, 27);
        assertTrue(CrawlerUtils.isOldLink("https://www.euronews.com/2026/12/19/story", today));
        assertTrue(CrawlerUtils.isOldLink("https://www.france24.com/en/europe/20261201-story", today));
        assertFalse(CrawlerUtils.isOldLink("https://www.euronews.com/2026/12/20/story", today));
        assertFalse(CrawlerUtils.isOldLink("https://www.bbc.com/news/articles/cw5yy4l24873o", today));
        assertFalse(CrawlerUtils.isOldLink("https://news.un.org/en/story/2026/12/1168001", today));
        assertFalse(CrawlerUtils.isOldLink("https://example.com/2026/99/99/story", today));
    }

    @Test
    void missingTimeFallsBackToFetchTime() throws Exception {
        SiteConfig dw = config("paused/dw");
        Instant found = CrawlerUtils.findPublishedAt(page(dw, "<h1>No time</h1>"), dw.articleTime());
        assertFalse(Duration.between(found, Instant.now()).abs().toSeconds() > 60);
    }
}
