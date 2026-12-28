package feeds;

import crawlercommons.robots.SimpleRobotRulesParser;
import java.io.IOException;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.jsoup.Connection;
import org.jsoup.Jsoup;

import static global.Constants.USER_AGENT;

/**
 * The only class in RSS-only mode that uses the network. It asks for the configured feeds and their robots.txt and
 * refuses every other address, including one a feed redirects to, so a report's page can never be requested.
 */
final class FeedFetcher {
    /** xml is null when the feed has not changed. */
    record Response(String xml, String etag, String lastModified) {}

    static final class FeedException extends IOException {
        final String reason;
        final Duration retryAfter;

        FeedException(String reason, String detail, Duration retryAfter) {
            super(reason + ": " + detail);
            this.reason = reason;
            this.retryAfter = retryAfter;
        }
    }

    private static final int MAX_BYTES = 2_000_000;
    private static final Pattern XML_ENCODING = Pattern.compile("^\\s*<\\?xml[^>]*encoding=[\"']([A-Za-z0-9._-]+)[\"']");

    private final Set<String> feeds;
    private final Map<String, byte[]> robots = new HashMap<>();
    private final Map<String, Long> lastRequests = new HashMap<>();
    private final int timeoutMs;
    private final long minimumPauseMs;

    FeedFetcher(List<FeedSource> sources, int timeoutMs, long minimumPauseMs) {
        this.feeds = new HashSet<>();
        sources.forEach(source -> feeds.addAll(source.feeds()));
        this.timeoutMs = timeoutMs;
        this.minimumPauseMs = minimumPauseMs;
    }

    Response fetch(String feed, FeedStateStore.State state) throws FeedException {
        if (!feeds.contains(feed)) throw new IllegalArgumentException("Not a configured feed: " + feed);
        long crawlDelayMs = requireRobotsPermission(feed);
        pause(feed, Math.max(minimumPauseMs, crawlDelayMs));
        Connection request = connect(feed);
        if (state.etag() != null) request.header("If-None-Match", state.etag());
        if (state.lastModified() != null) request.header("If-Modified-Since", state.lastModified());
        Connection.Response response = execute(request, feed);
        int status = response.statusCode();
        if (status == 304) {
            // A 304 may carry newer validators. Without them the old ones still hold.
            return new Response(null, header(response, "ETag", state.etag()), header(response, "Last-Modified", state.lastModified()));
        }
        // A moved feed needs its config changed, because following it could end on a page.
        if (status >= 300 && status < 400) throw new FeedException("feed_moved", feed + " -> " + response.header("Location"), null);
        if (status != 200) throw new FeedException("http_" + status, feed, retryAfter(response.header("Retry-After"), Instant.now()));
        byte[] bytes = body(response, feed);
        if (bytes.length > MAX_BYTES) throw new FeedException("feed_too_large", feed, null);
        String xml = decode(bytes, response.charset());
        if (!PublisherFeed.isFeed(xml)) throw new FeedException("not_a_feed", feed, null);
        return new Response(xml, response.header("ETag"), response.header("Last-Modified"));
    }

    /** Returns the site's own crawl delay in milliseconds, negative when it sets none. */
    private long requireRobotsPermission(String feed) throws FeedException {
        String address = URI.create(feed).resolve("/robots.txt").toString();
        byte[] text = robots.get(address);
        if (text == null) {
            pause(address, minimumPauseMs);
            Connection.Response response = execute(connect(address), address);
            int status = response.statusCode();
            if (status == 429 || status >= 500) {
                throw new FeedException("http_" + status, address, retryAfter(response.header("Retry-After"), Instant.now()));
            }
            // No robots.txt means no rules. Any other answer leaves the rules unknown.
            if (status == 404 || status == 410) text = new byte[0];
            else if (status == 200) text = body(response, address);
            else throw new FeedException("robots_unavailable", address, null);
            robots.put(address, text);
        }
        var rules = new SimpleRobotRulesParser().parseContent(address, text, "text/plain", USER_AGENT);
        if (!rules.isAllowed(feed)) throw new FeedException("robots_disallowed", feed, null);
        return rules.getCrawlDelay();
    }

    /** Keeps requests to one host apart. */
    private void pause(String url, long pauseMs) throws FeedException {
        String host = URI.create(url).getHost();
        Long last = lastRequests.get(host);
        long wait = last == null ? 0 : last + pauseMs - System.currentTimeMillis();
        try {
            if (wait > 0) Thread.sleep(wait);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new FeedException("network_error", "interrupted before " + url, null);
        }
        lastRequests.put(host, System.currentTimeMillis());
    }

    private Connection connect(String url) {
        return Jsoup.connect(url).userAgent(USER_AGENT).timeout(timeoutMs).maxBodySize(MAX_BYTES + 1)
                .followRedirects(false).ignoreHttpErrors(true).ignoreContentType(true);
    }

    private static Connection.Response execute(Connection request, String url) throws FeedException {
        try {
            return request.execute();
        } catch (IOException e) {
            throw networkFailure(e, url);
        }
    }

    private static byte[] body(Connection.Response response, String url) throws FeedException {
        try {
            return response.bodyAsBytes();
        } catch (java.io.UncheckedIOException e) {
            throw networkFailure(e.getCause(), url);
        }
    }

    private static FeedException networkFailure(IOException e, String url) {
        return new FeedException(e instanceof SocketTimeoutException ? "timeout" : "network_error", url + " (" + e.getMessage() + ")", null);
    }

    private static String header(Connection.Response response, String name, String fallback) {
        String value = response.header(name);
        return value == null ? fallback : value;
    }

    /** Seconds or a date, at most a week. */
    static Duration retryAfter(String value, Instant now) {
        if (value == null) return null;
        Duration wait;
        try {
            wait = value.strip().matches("\\d{1,9}") ? Duration.ofSeconds(Long.parseLong(value.strip()))
                    : Duration.between(now, ZonedDateTime.parse(value.strip(), DateTimeFormatter.RFC_1123_DATE_TIME).toInstant());
        } catch (DateTimeParseException unreadable) {
            return null;
        }
        return wait.compareTo(Duration.ofDays(7)) > 0 ? Duration.ofDays(7) : wait;
    }

    static String decode(byte[] bytes, String headerCharset) {
        Charset charset = StandardCharsets.UTF_8;
        String name = headerCharset;
        if (name == null) {
            var declared = XML_ENCODING.matcher(new String(bytes, 0, Math.min(bytes.length, 200), StandardCharsets.ISO_8859_1));
            if (declared.find()) name = declared.group(1);
        }
        try {
            if (name != null) charset = Charset.forName(name);
        } catch (IllegalArgumentException unknown) {
            // Keep UTF-8.
        }
        String text = new String(bytes, charset);
        return text.startsWith("\uFEFF") ? text.substring(1) : text;
    }
}
