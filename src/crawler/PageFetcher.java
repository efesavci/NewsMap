package crawler;

import crawlercommons.robots.BaseRobotRules;
import java.io.IOException;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.jsoup.Connection;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;

import static global.Constants.USER_AGENT;

/**
 * Fetches one page at a time for one source. Redirects are followed here rather than by jsoup, so that every
 * hop is checked against robots.txt and a loop is recognised at once instead of after 20 requests.
 */
final class PageFetcher {
    record Page(String url, Document document) {}

    /** A page that could not be used, with a short stable reason for the run's diagnostics. */
    static final class FetchException extends IOException {
        final String reason;

        FetchException(String reason, String detail) {
            super(reason + ": " + detail);
            this.reason = reason;
        }

        boolean refused() {
            return reason.equals("http_401") || reason.equals("http_403") || rateLimited();
        }

        boolean rateLimited() {
            return reason.equals("http_429");
        }
    }

    static final int MAX_REDIRECTS = 5;
    // jsoup keeps 2 MB by default and drops the rest silently. CNN pages run to about 8 MB.
    private static final int MAX_PAGE_BYTES = 16 * 1024 * 1024;

    private final BaseRobotRules rules;
    private final long pauseMs;
    private long lastRequestAt = 0;

    PageFetcher(BaseRobotRules rules, long minimumPauseMs) {
        this.rules = rules;
        this.pauseMs = rules == null ? minimumPauseMs : Math.max(minimumPauseMs, rules.getCrawlDelay());
    }

    /** At least the site's own Crawl-delay. */
    long pauseMs() {
        return pauseMs;
    }

    Page fetch(String startUrl) throws IOException {
        List<String> chain = new ArrayList<>();
        Map<String, String> cookies = new HashMap<>();
        String url = startUrl;
        while (true) {
            if (rules == null || !rules.isAllowed(url)) throw new FetchException("robots_disallowed", url);
            chain.add(url);
            Connection.Response response = request(url, cookies);
            int status = response.statusCode();
            if (status < 300) {
                String type = response.contentType();
                if (type != null && !type.contains("html") && !type.contains("xml")) throw new FetchException("not_html", url);
                return new Page(url, response.parse());
            }

            String location = response.header("Location");
            if (status >= 400 || location == null) throw new FetchException("http_" + status, url);
            // Some sites set a cookie and send the reader back to the same address, so a repeat
            // is only a loop when nothing changed.
            boolean cookiesChanged = !cookies.entrySet().containsAll(response.cookies().entrySet());
            cookies.putAll(response.cookies());
            String next = resolve(url, location);
            if (!sameSite(startUrl, next)) throw new FetchException("redirect_off_site", startUrl + " -> " + next);
            if (chain.contains(next) && !cookiesChanged) {
                throw new FetchException("redirect_loop", String.join(" -> ", chain) + " -> " + next);
            }
            if (chain.size() > MAX_REDIRECTS) throw new FetchException("redirect_limit", String.join(" -> ", chain));
            url = next;
        }
    }

    private Connection.Response request(String url, Map<String, String> cookies) throws IOException {
        pause();
        try {
            return Jsoup.connect(url).timeout(10_000).userAgent(USER_AGENT).maxBodySize(MAX_PAGE_BYTES)
                    .cookies(cookies).followRedirects(false).ignoreHttpErrors(true)
                    .ignoreContentType(true).execute();
        } catch (SocketTimeoutException e) {
            throw new FetchException("timeout", url);
        } catch (IOException | IllegalArgumentException e) {
            throw new FetchException("network_error", url + " (" + e.getMessage() + ")");
        }
    }

    private void pause() throws IOException {
        long wait = lastRequestAt + pauseMs - System.currentTimeMillis();
        try {
            if (wait > 0) Thread.sleep(wait);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new FetchException("interrupted", "stopped while waiting");
        }
        lastRequestAt = System.currentTimeMillis();
    }

    private static String resolve(String base, String location) throws FetchException {
        try {
            return URI.create(base).resolve(location.trim().replace(" ", "%20")).toString();
        } catch (IllegalArgumentException e) {
            throw new FetchException("bad_redirect", base);
        }
    }

    /** robots.txt was read for one host, so other hosts are left alone. A www prefix is ignored. */
    static boolean sameSite(String a, String b) {
        String host = host(a);
        return host != null && host.equals(host(b));
    }

    private static String host(String url) {
        try {
            URI uri = URI.create(url);
            String scheme = uri.getScheme();
            if (uri.getHost() == null || scheme == null || !scheme.toLowerCase(Locale.ROOT).startsWith("http")) return null;
            String host = uri.getHost().toLowerCase(Locale.ROOT);
            return host.startsWith("www.") ? host.substring(4) : host;
        } catch (IllegalArgumentException e) {
            return null;
        }
    }
}
