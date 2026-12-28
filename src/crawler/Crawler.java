package crawler;
import org.jetbrains.annotations.Nullable;
import storage.Article;
import storage.SiteConfig;
import org.apache.commons.codec.digest.DigestUtils;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;

import java.io.*;
import java.net.MalformedURLException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Pattern;
import static global.Constants.*;
import java.net.URI;
import static crawler.CrawlerUtils.*;

public class Crawler {
    public record CrawlStats(
            String source,
            int candidates,
            int fetched,
            int skippedKnown,
            int empty,
            int failed,
            long durationMs,
            Map<String, Integer> reasons
    ) {}

    static final long PAUSE_MS = 1_000;
    // CrawlerBuilder cancels sources after five minutes, which would lose their results.
    private static final long TIME_BUDGET_MS = 4 * 60_000;
    private static final int MAX_REFUSALS_IN_A_ROW = 5;

    private final SiteConfig config;
    private final Set<String> visited = new HashSet<>();
    private final CrawlLedger ledger;

    private int maxArticlesToFetch;
    private int currentArticlesFetched = 0;
    private int articleCandidates = 0;
    private int skippedKnown = 0;
    private int emptyArticles = 0;
    private int failedArticles = 0;
    private int refusalsInARow = 0;
    private boolean stopped = false;
    private long deadline = Long.MAX_VALUE;
    /** Why links were left out and pages failed. Kept per run so a source's trouble can be read without the log. */
    private final Map<String, Integer> reasons = new TreeMap<>();
    private final Set<String> leftOut = new HashSet<>();
    private final List<Pattern> excludedPaths;
    private final PageFetcher fetcher;

    private final FileFormat outputFormat;
    private final boolean outputAsBatch;

    @Nullable
    private final File batchFile;

    @Nullable
    private final Writer batchFileWriter;

    @Nullable
    private final FileOutputStream batchStream;

    public Crawler(
            SiteConfig config,
            int maxArticlesToFetch,
            FileFormat outputFormat,
            boolean isConcurrent,
            Instant crawlRunTimestamp,
            CrawlLedger ledger
    ) throws IOException {
        this(config, maxArticlesToFetch, outputFormat, isConcurrent, crawlRunTimestamp, ledger, PAUSE_MS);
    }

    Crawler(
            SiteConfig config,
            int maxArticlesToFetch,
            FileFormat outputFormat,
            boolean isConcurrent,
            Instant crawlRunTimestamp,
            CrawlLedger ledger,
            long pauseMs
    ) throws IOException {
        crawler_info("Initializing Crawler for " + config.baseUrl());
        this.config = config;
        this.maxArticlesToFetch = maxArticlesToFetch;
        this.outputFormat = outputFormat;
        this.ledger = ledger;
        this.excludedPaths = config.excludedPaths().stream().map(Pattern::compile).toList();
        this.fetcher = new PageFetcher(config.rules(), pauseMs);
        this.outputAsBatch = switch (outputFormat) {
            case JSONL, PARQUET -> true;
            default -> false;
        };
        if (outputAsBatch) {
            String extension = FileFormat.getExtensionFromFormat(outputFormat);
            this.batchFile = createBatchFile(config, extension, crawlRunTimestamp, isConcurrent);
            if (!batchFile.exists()) {
                batchFile.getParentFile().mkdirs();
                batchFile.createNewFile();
            }
            this.batchStream = new FileOutputStream(batchFile, true);
            this.batchFileWriter = new BufferedWriter(new OutputStreamWriter(batchStream, java.nio.charset.StandardCharsets.UTF_8));
        } else {
            this.batchFile = null;
            this.batchFileWriter = null;
            this.batchStream = null;
        }
    }

    public CrawlStats crawl() {
        long startedAt = System.currentTimeMillis();
        deadline = startedAt + TIME_BUDGET_MS;
        crawler_info("Starting crawl for: " + config.baseUrl());
        try {
            crawl(config.baseUrl(), 0);
        } catch (Exception e) {
            crawler_error("Fatal crawler_error during crawl: " + e.getMessage());
            e.printStackTrace();
        } finally {
            close();
        }
        crawler_info("Summary for " + config.baseUrl() + ": " + articleCandidates + " candidates, "
                + currentArticlesFetched + " new, " + skippedKnown + " known, " + emptyArticles + " empty, "
                + failedArticles + " failed, reasons " + reasons);
        return new CrawlStats(
                config.baseUrl(), articleCandidates, currentArticlesFetched, skippedKnown,
                emptyArticles, failedArticles, System.currentTimeMillis() - startedAt, Map.copyOf(reasons)
        );
    }

    /** Main recursive crawler entry point */
    public void crawl(String url, int depth) throws Exception {
        if (depth > config.maxDepth()) {
            crawler_info("Max depth reached @ " + url);
            return;
        }
        if (isFinished()) return;
        if (visited.contains(url)) return;
        if (!isAllowed(url)) {
            if (depth == 0) {
                failedArticles++;
                count(config.rules() == null ? "robots_unavailable" : "robots_disallowed");
            }
            crawler_warn("Skipping disallowed URL: " + url);
            return;
        }

        visited.add(url);

        Document doc;
        try {
            doc = fetch(url).document();
            ledger.clearFailure(url);
        } catch (IOException e) {
            String reason = e instanceof PageFetcher.FetchException f ? f.reason : "network_error";
            failedArticles++;
            count("section_" + reason);
            // The start page is tried every run. Other sections wait like articles do.
            if (depth > 0 && !reason.equals("interrupted")) ledger.recordFailure(url, config.baseUrl(), reason, Instant.now());
            crawler_error("Failed to fetch page: " + url + " (" + e.getMessage() + ")");
            return;
        }

        extractArticles(doc);
        if (isFinished()) return;

        followTopics(doc, depth);
    }

    //===========================================
    // Extract Article Pages
    //===========================================
    private void extractArticles(Document doc) {
        for (String sel : config.articleSelectors()) {
            for (Element link : doc.select(sel)) {

                String articleUrl = CrawlLedger.canonicalize(link.absUrl("href"));

                if (visited.contains(articleUrl) || leftOut.contains(articleUrl)) continue;
                // Links left out here never use up the article budget.
                String skipReason = skipReason(articleUrl);
                if (skipReason != null) {
                    leftOut.add(articleUrl);
                    count(skipReason);
                    continue;
                }
                articleCandidates++;
                if (!ledger.claimIfNew(articleUrl)) {
                    visited.add(articleUrl);
                    skippedKnown++;
                    if (isFinished()) return;
                    continue;
                }

                visited.add(articleUrl);
                try {
                    PageFetcher.Page page = fetch(articleUrl);
                    String redirected = CrawlLedger.canonicalize(page.url());
                    if (!redirected.equals(articleUrl) && isExcluded(redirected)) {
                        fail(articleUrl, "redirect_excluded");
                        emptyArticles++;
                        continue;
                    }

                    Article article = parse(page.document(), articleUrl);
                    String problem = ArticleExtractor.problem(article);
                    if (problem != null) {
                        fail(articleUrl, problem);
                        emptyArticles++;
                        crawler_warn("Skipping article (" + problem + "): " + articleUrl);
                        continue;
                    }

                    switch (outputFormat) {
                        case JSON -> article.saveAsSingleJSON();
                        case JSONL -> article.appendToJsonBatch(batchFileWriter);
                        // case PARQUET -> article.appendToParquetBatch();
                    }

                    // Persist the input before declaring its canonical URL fetched.
                    if (batchFileWriter != null) {
                        batchFileWriter.flush();
                        batchStream.getFD().sync();
                    }
                    ledger.record(article);
                    ledger.clearFailure(articleUrl);

                    crawler_info("Saved article: " + articleUrl);
                    currentArticlesFetched++;

                } catch (PageFetcher.FetchException e) {
                    fail(articleUrl, e.reason);
                    failedArticles++;
                    crawler_error("Failed to fetch article: " + e.getMessage());
                } catch (IOException e) {
                    fail(articleUrl, "io_error");
                    failedArticles++;
                    crawler_error("I/O crawler_error @ " + articleUrl + ": " + e.getMessage());
                } catch (Exception e) {
                    fail(articleUrl, "parse_error");
                    failedArticles++;
                    crawler_error("Unexpected crawler_error parsing article: " + articleUrl);
                    e.printStackTrace();
                }

                if (isFinished()) return;
            }
        }
    }


    //===========================================
    // Follow Topic / Category Links
    //===========================================
    private void followTopics(Document doc, int depth) {

        for (String sel : config.topicSelectors()) {
            for (Element link : doc.select(sel)) {
                String topicUrl = link.absUrl("href");
                if (visited.contains(topicUrl) || leftOut.contains(topicUrl)) continue;
                String skipReason = skipReason(topicUrl);
                if (skipReason != null) {
                    leftOut.add(topicUrl);
                    count("section_" + skipReason);
                    continue;
                }

                try {
                    crawl(topicUrl, depth + 1);
                } catch (Exception e) {
                    crawler_error("Error crawling topic: " + topicUrl);
                    e.printStackTrace();
                }

                if (isFinished()) return;
            }
        }
    }

    //===========================================
    // Helpers
    //===========================================
    private boolean isFinished() {
        if (!stopped && System.currentTimeMillis() + fetcher.pauseMs() >= deadline) stop("stopped_time_budget");
        return stopped || isMaxArticlesReached();
    }

    /** Ends this source for the current run. The next run picks up what is left. */
    private void stop(String reason) {
        stopped = true;
        count(reason);
        crawler_warn("Stopping " + config.baseUrl() + " for this run: " + reason);
    }

    private PageFetcher.Page fetch(String url) throws IOException {
        try {
            PageFetcher.Page page = fetcher.fetch(url);
            refusalsInARow = 0;
            return page;
        } catch (PageFetcher.FetchException e) {
            refusalsInARow = e.refused() ? refusalsInARow + 1 : 0;
            if (e.rateLimited() || refusalsInARow >= MAX_REFUSALS_IN_A_ROW) stop("stopped_refused");
            if (e.reason.equals("interrupted")) stop("stopped_interrupted");
            throw e;
        }
    }

    private void count(String reason) {
        reasons.merge(reason, 1, Integer::sum);
    }

    private void fail(String articleUrl, String reason) {
        ledger.releaseClaim(articleUrl);
        // An interrupted wait says nothing about the page.
        if (!reason.equals("interrupted")) ledger.recordFailure(articleUrl, config.baseUrl(), reason, Instant.now());
        count(reason);
    }

    /** Why a link should not be fetched now, or null when it should. */
    private String skipReason(String url) {
        if (!PageFetcher.sameSite(config.baseUrl(), url)) return "link_off_site";
        if (isExcluded(url)) return "link_excluded";
        if (!isAllowed(url)) return "link_robots";
        // Section pages link back for weeks.
        if (isOldLink(url, LocalDate.now(ZoneOffset.UTC))) return "link_old";
        if (ledger.isWaiting(url, Instant.now())) return "link_waiting_retry";
        return null;
    }

    private boolean isExcluded(String url) {
        String path = URI.create(url).getPath();
        return excludedPaths.stream().anyMatch(p -> p.matcher(path).find());
    }

    private boolean isMaxArticlesReached() {
        if (articleCandidates - skippedKnown >= maxArticlesToFetch || articleCandidates >= 3L * maxArticlesToFetch) {
            crawler_info("Article candidate budget reached: " + articleCandidates +
                    " (new: " + currentArticlesFetched + ", known: " + skippedKnown + ")");
            return true;
        }
        return false;
    }
    /**
     * Local check for robots.txt permissions using the rules inside SiteConfig.
     * Returns true if URL is allowed for this crawler's user agent.
     */
    private boolean isAllowed(String url) {
        try {
            if (config.rules() == null) {
                crawler_error("No robots rules loaded for: " + config.baseUrl());
                return false;
            }
            return config.rules().isAllowed(url);
        } catch (Exception e) {
            crawler_error("Robots check failed for " + url + " (" + e.getMessage() + ")");
            return false; // safest default
        }
    }

    public void close() {
        if (batchFileWriter != null) {
            try {
                batchFileWriter.close();
            } catch (IOException ignored) {}
        }
    }

    /** Parses an article Document into an Article record */
    private Article parse(Document doc, String url) throws MalformedURLException {
        String title = ArticleExtractor.title(doc, config);

        // --- Timestamp extraction ---
        Instant publishedAt = findPublishedAt(doc, config.articleTime());

        // --- Parse article body ---
        String body = ArticleExtractor.body(doc, config);

        // --- ID + host extraction ---
        String id = DigestUtils.sha256Hex(url);
        String host = URI.create(config.baseUrl()).toURL().getHost();
        if (host == null) host = "unknown";

        // --- Timestamp parsing ---
        return new Article(
                id,
                url,
                title,
                body,
                host,
                timeStampFormatter.format(publishedAt),
                timeStampFormatter.format(Instant.now())
        );
    }


    public SiteConfig getSiteConfig() {
        return config;
    }









}
