package feeds;

import java.net.URI;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import org.jsoup.Jsoup;
import org.jsoup.parser.Parser;

/** Extract candidates only. Caller still applies article filters, robots and the crawl ledger. */
public final class PublisherFeed {
    private PublisherFeed() {}

    public static List<String> links(String xml, URI feed, String publisherHost, int limit) {
        if (limit <= 0) return List.of();
        if (xml.length() > 2_000_000) throw new IllegalArgumentException("Feed too large");
        var doc = Jsoup.parse(xml, feed.toString(), Parser.xmlParser());
        Set<String> urls = new LinkedHashSet<>();
        for (var entry : doc.select("rss > channel > item, feed > entry")) {
            for (var link : entry.children()) {
                if (!link.normalName().equals("link")) continue;
                boolean atom = entry.normalName().equals("entry");
                String rel = link.attr("rel");
                if (atom && !rel.isBlank() && !rel.equalsIgnoreCase("alternate")) continue;
                String raw = atom ? link.attr("href").strip() : link.text().strip();
                if (raw.isEmpty() || raw.startsWith("#")) continue;
                try {
                    URI target = feed.resolve(raw.split("#", 2)[0]);
                    if (!"https".equalsIgnoreCase(target.getScheme())
                            || !publisherHost.equalsIgnoreCase(target.getHost())
                            || target.getRawUserInfo() != null || target.getPort() != -1) continue;
                    urls.add(target.toASCIIString());
                    if (urls.size() >= limit) return List.copyOf(urls);
                    break;
                } catch (IllegalArgumentException ignored) {
                    // A broken link must not discard the rest of the feed.
                }
            }
        }
        return List.copyOf(urls);
    }
}
