package crawler;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import storage.Article;

class CrawlLedgerTest {
    @TempDir
    Path folder;

    @Test
    void canonicalAddressesKeepTheirEscapes() {
        assertEquals("https://www.france24.com/en/video/20261226-el-ni%C3%B1o?a=%20b",
                CrawlLedger.canonicalize("HTTPS://www.France24.com:443/en/video/20261226-el-ni%C3%B1o/?utm_source=x&a=%20b#top"));
        assertEquals("https://example.com/ni%C3%B1o", CrawlLedger.canonicalize("https://example.com/niño"));
        assertEquals("http://example.com:8080/", CrawlLedger.canonicalize("http://example.com:8080"));
    }

    @Test
    void articlesStoredWithDoubledEscapesAreStillKnown() {
        CrawlLedger ledger = new CrawlLedger(folder.resolve("ledger.db"));
        ledger.record(new Article("id", "https://example.com/ni%25C3%25B1o", "t", "b", "s", "p", "c"));
        assertFalse(ledger.claimIfNew("https://example.com/ni%C3%B1o"));
        assertTrue(ledger.claimIfNew("https://example.com/other"));
    }

    @Test
    void failuresWaitLongerEachTimeAndClearOnSuccess() {
        CrawlLedger ledger = new CrawlLedger(folder.resolve("ledger.db"));
        Instant now = Instant.parse("2026-12-28T00:00:00Z");
        String url = "https://example.com/a";
        assertFalse(ledger.isWaiting(url, now));
        ledger.recordFailure(url, "s", "empty_body", now);
        assertTrue(ledger.isWaiting(url, now.plus(Duration.ofHours(5))));
        assertFalse(ledger.isWaiting(url, now.plus(Duration.ofHours(6))));
        ledger.recordFailure(url, "s", "empty_body", now);
        assertTrue(ledger.isWaiting(url, now.plus(Duration.ofHours(23))));
        ledger.clearFailure(url);
        assertFalse(ledger.isWaiting(url, now));
        assertEquals(Duration.ofHours(1), CrawlLedger.retryDelay("timeout", 1));
        assertEquals(Duration.ofHours(24), CrawlLedger.retryDelay("http_503", 99));
        assertEquals(Duration.ofHours(168), CrawlLedger.retryDelay("http_403", 99));
    }

    @Test
    void oldLinksUseOnlyRealDatesInThePath() {
        LocalDate today = LocalDate.of(2026, 12, 28);
        String site = "https://example.com";
        assertTrue(CrawlerUtils.isOldLink(site + "/news/2026/9/4/story", today));
        assertTrue(CrawlerUtils.isOldLink(site + "/news/2026/12/2/story", today));
        assertTrue(CrawlerUtils.isOldLink(site + "/en/20261220-story", today));
        assertFalse(CrawlerUtils.isOldLink(site + "/en/20261221-story", today), "exactly seven days old");
        assertFalse(CrawlerUtils.isOldLink(site + "/en/20270101-story", today));
        for (String notADate : java.util.List.of("/en/20261340-story", "/2026/2/30/story", "/2026/00/10/story",
                "/story?from=/2026/01/01/", "/story#/20260101-", "/en/story/2026/12/1168001")) {
            assertFalse(CrawlerUtils.isOldLink(site + notADate, today), notADate);
        }
    }
}
