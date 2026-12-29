package feeds;

import static global.Constants.ARTICLE_DIR;
import static global.Constants.batchFileTimeStampFormatter;
import static global.Constants.timeStampFormatter;

import crawler.CrawlLedger;
import crawler.Crawler.CrawlStats;
import crawler.CrawlerBuilder.CrawlResult;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.apache.commons.codec.digest.DigestUtils;
import storage.Article;
import storage.ArticleTitles;

/**
 * Collects reports from publishers' feeds alone. It writes the same article files as the page crawler and shares its
 * ledger, so batching, embedding, matching and locations work unchanged.
 */
public final class FeedIngest {
    static final Duration MAX_AGE = Duration.ofDays(7);
    private static final int MAX_ENTRIES = 1_000;

    private final List<FeedSource> sources;
    private final FeedFetcher fetcher;
    private final FeedStateStore states;
    private final CrawlLedger ledger;
    private final Path articles;
    private final int maxNewPerSource;

    public static FeedIngest standard(int maxNewPerSource) throws IOException {
        return new FeedIngest(FeedSource.load(FeedSource.FOLDER, FeedSource.PAUSED_FOLDERS),
                Path.of("data/crawl-ledger.db"), Path.of(ARTICLE_DIR), maxNewPerSource, 10_000, 1_000);
    }

    FeedIngest(List<FeedSource> sources, Path database, Path articles, int maxNewPerSource, int timeoutMs, long pauseMs) {
        if (sources.isEmpty()) throw new IllegalArgumentException("No feeds configured in " + FeedSource.FOLDER);
        this.sources = sources;
        this.fetcher = new FeedFetcher(sources, timeoutMs, pauseMs);
        this.states = new FeedStateStore(database);
        this.ledger = new CrawlLedger(database);
        this.articles = articles;
        this.maxNewPerSource = maxNewPerSource;
    }

    public static void main(String[] args) throws IOException {
        System.out.println(standard(100).run().sources());
    }

    public CrawlResult run() {
        Instant now = Instant.now();
        List<CrawlStats> stats = new ArrayList<>();
        for (FeedSource source : sources) {
            CrawlStats result = new SourceRun(source, now).run();
            System.out.println("[FEEDS] " + source.host() + ": " + result.candidates() + " candidates, " + result.fetched()
                    + " new, " + result.skippedKnown() + " known, " + result.failed() + " failed, reasons " + result.reasons());
            stats.add(result);
        }
        return new CrawlResult(List.copyOf(stats), ledger.size());
    }

    private final class SourceRun {
        private final FeedSource source;
        private final Instant now;
        private final Map<String, Integer> reasons = new TreeMap<>();
        private int candidates;
        private int saved;
        private int known;
        private int empty;
        private int failed;

        SourceRun(FeedSource source, Instant now) {
            this.source = source;
            this.now = now;
        }

        CrawlStats run() {
            long startedAt = System.nanoTime();
            for (String feed : source.feeds()) {
                FeedStateStore.State state = states.get(feed);
                if (state.retryAt().isAfter(now)) {
                    count("feed_waiting_retry");
                    continue;
                }
                try {
                    FeedFetcher.Response response = fetcher.fetch(feed, state);
                    boolean complete = true;
                    if (response.xml() == null) count("feed_not_modified");
                    else {
                        // One more than is read, to notice a feed that is cut off.
                        var entries = PublisherFeed.entries(response.xml(), URI.create(feed), source.host(), MAX_ENTRIES + 1);
                        boolean cutOff = entries.size() > MAX_ENTRIES;
                        if (cutOff) count("feed_too_long");
                        complete = save(cutOff ? entries.subList(0, MAX_ENTRIES) : entries) && !cutOff;
                    }
                    // Without validators the next run gets the whole feed again, and with it the reports left over.
                    states.succeeded(feed, complete ? response.etag() : null, complete ? response.lastModified() : null, now);
                } catch (FeedFetcher.FeedException e) {
                    failed++;
                    count("feed_" + e.reason.replaceFirst("^feed_", ""));
                    states.failed(feed, e.reason, e.retryAfter, now);
                    System.err.println("[FEEDS] " + e.getMessage());
                } catch (IOException e) {
                    // The disk failed, not the publisher. Asking again next run costs nothing.
                    failed++;
                    count("io_error");
                    System.err.println("[FEEDS] Could not save reports from " + feed + ": " + e.getMessage());
                }
            }
            return new CrawlStats("https://" + source.host(), candidates, saved, known, empty, failed,
                    (System.nanoTime() - startedAt) / 1_000_000, Map.copyOf(reasons));
        }

        /** Returns false when new reports are left for the next run. */
        private boolean save(List<PublisherFeed.Entry> entries) throws IOException {
            List<Article> found = new ArrayList<>();
            boolean complete = true;
            for (PublisherFeed.Entry entry : entries) {
                String url = CrawlLedger.canonicalize(source.articleUrl(entry.url()));
                String skip = skipReason(entry, url);
                if (skip != null) {
                    count(skip);
                    continue;
                }
                candidates++;
                if (!ledger.claimIfNew(url)) {
                    known++;
                    continue;
                }
                if (saved + found.size() >= maxNewPerSource) {
                    ledger.releaseClaim(url);
                    count("over_limit");
                    complete = false;
                    continue;
                }
                if (entry.title().isBlank()) {
                    ledger.releaseClaim(url);
                    empty++;
                    count("no_title");
                    continue;
                }
                found.add(article(entry, url));
            }
            if (found.isEmpty()) return complete;
            try {
                append(found);
            } catch (IOException e) {
                found.forEach(article -> ledger.releaseClaim(article.url()));
                throw e;
            }
            // Only after the text is on disk, as in the page crawler.
            for (Article article : found) {
                ledger.record(article);
                saved++;
            }
            return complete;
        }

        private String skipReason(PublisherFeed.Entry entry, String url) {
            if (source.excludes(url)) return "link_excluded";
            if (source.excludesCategory(entry.categories())) return "category_excluded";
            if (source.excludesAuthor(entry.authors())) return "author_excluded";
            if (source.excludesText(entry.title(), entry.text())) return "text_excluded";
            if (ArticleTitles.isSitePage(entry.title())) return "site_page";
            if (entry.publishedAt() != null && entry.publishedAt().isBefore(now.minus(MAX_AGE))) return "link_old";
            return null;
        }

        private Article article(PublisherFeed.Entry entry, String url) {
            Instant published = entry.publishedAt();
            if (published == null) count("no_date");
            if (published == null || published.isAfter(now)) published = now;
            // The embedding step drops articles without text, so a headline stands in for it.
            String body = entry.text();
            if (body.isBlank() || body.equalsIgnoreCase(entry.title())) {
                count("headline_only");
                body = entry.title();
            }
            return new Article(DigestUtils.sha256Hex(url), url, entry.title(), body, source.host(),
                    timeStampFormatter.format(published), timeStampFormatter.format(now),
                    // Names are kept only where a licence needs them.
                    source.licence() == null ? "" : entry.byline());
        }

        private void append(List<Article> found) throws IOException {
            Files.createDirectories(articles);
            Path file = articles.resolve("articles_" + batchFileTimeStampFormatter.format(now) + "_feeds.jsonl");
            try (var stream = new FileOutputStream(file.toFile(), true);
                 var writer = new OutputStreamWriter(stream, StandardCharsets.UTF_8)) {
                for (Article article : found) article.appendToJsonBatch(writer);
                writer.flush();
                stream.getFD().sync();
            }
        }

        private void count(String reason) {
            reasons.merge(reason, 1, Integer::sum);
        }
    }
}
