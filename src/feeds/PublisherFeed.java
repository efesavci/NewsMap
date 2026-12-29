package feeds;

import java.net.URI;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.time.format.ResolverStyle;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.jsoup.Jsoup;
import org.jsoup.nodes.Element;
import org.jsoup.parser.Parser;

/** Reads RSS and Atom. Caller still applies exclusions and the crawl ledger. */
public final class PublisherFeed {
    /** One report as the feed gives it. Text is plain and may be empty. The time is null when missing or unreadable. */
    public record Entry(String url, String title, String text, Instant publishedAt,
                        List<String> categories, List<String> authors) {
        public Entry(String url, String title, String text, Instant publishedAt) {
            this(url, title, text, publishedAt, List.of(), List.of());
        }

        /**
         * Names only, for a credit. Mail and web addresses are dropped, and so are names of accounts rather than people,
         * such as "eng editor 1" on Prachatai or "Guest Contributor" on Global Voices.
         */
        public String byline() {
            return authors.stream()
                    .map(author -> author.replaceFirst("^\\S+@\\S+\\s*\\((.+)\\)$", "$1")
                            .replaceAll("<[^>]*>|\\S+@\\S+|https?://\\S+|\\S*\\s*[\\[(]at[\\])]\\s*\\S*", " ")
                            .replaceAll("[\\p{Cntrl}\\s]+", " ").replaceAll("^[\\s,;()-]+|[\\s,;(-]+$", "").strip())
                    .filter(name -> !name.isEmpty() && !ACCOUNT.matcher(name).matches())
                    .distinct().collect(Collectors.joining(", "));
        }
    }

    private static final Pattern ACCOUNT = Pattern.compile(
            "(?i)(?:\\w+[ _-])?(?:editor|admin|administrator|staff|webmaster|user|guest(?: contributor| author)?)[ _-]?\\d*");

    /** The caller reads up to 2 MB, and no character takes less than one byte. */
    static final int MAX_LENGTH = 2_000_000;

    private static final List<String> TEXT_FIELDS = List.of("content:encoded", "content", "description", "summary");
    // An update time is the last resort, because it moves when a report is edited.
    private static final List<String> TIME_FIELDS = List.of("pubdate", "published", "dc:date", "updated");
    private static final DateTimeFormatter RSS_TIME =
            DateTimeFormatter.ofPattern("d MMM [uuuu][uu] H:mm[:ss] Z", Locale.ENGLISH);
    /** Eurasianet gives a day without a time, such as "Dec 22, 2026". */
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("MMM d, uuuu", Locale.ENGLISH)
            .withResolverStyle(ResolverStyle.STRICT);
    private static final Map<String, String> ZONES = Map.of("GMT", "+0000", "UTC", "+0000", "UT", "+0000", "Z", "+0000",
            "EST", "-0500", "EDT", "-0400", "PST", "-0800", "PDT", "-0700");

    private PublisherFeed() {}

    public static List<String> links(String xml, URI feed, String publisherHost, int limit) {
        return entries(xml, feed, publisherHost, limit).stream().map(Entry::url).toList();
    }

    /** Entries in feed order, one per link. Links to other hosts are left out. */
    public static List<Entry> entries(String xml, URI feed, String publisherHost, int limit) {
        if (limit <= 0) return List.of();
        if (xml.length() > MAX_LENGTH) throw new IllegalArgumentException("Feed too large");
        var doc = Jsoup.parse(xml, feed.toString(), Parser.xmlParser());
        Map<String, Entry> entries = new LinkedHashMap<>();
        for (var entry : doc.select("rss > channel > item, rdf|RDF > item, feed > entry")) {
            String url = link(entry, feed, publisherHost);
            if (url == null || entries.containsKey(url)) continue;
            entries.put(url, new Entry(url, title(entry), text(entry), publishedAt(entry),
                    categories(entry), authors(entry)));
            if (entries.size() >= limit) break;
        }
        return List.copyOf(entries.values());
    }

    static boolean isFeed(String xml) {
        return xml.length() <= MAX_LENGTH
                && Jsoup.parse(xml, "", Parser.xmlParser()).selectFirst("rss > channel, rdf|RDF > channel, feed") != null;
    }

    private static String link(Element entry, URI feed, String publisherHost) {
        boolean atom = entry.normalName().equals("entry");
        for (var link : entry.children()) {
            if (!link.normalName().equals("link")) continue;
            String rel = link.attr("rel");
            if (atom && !rel.isBlank() && !rel.equalsIgnoreCase("alternate")) continue;
            String raw = atom ? link.attr("href").strip() : link.text().strip();
            if (raw.isEmpty() || raw.startsWith("#")) continue;
            try {
                URI target = feed.resolve(raw.split("#", 2)[0]);
                if (!"https".equalsIgnoreCase(target.getScheme())
                        || !publisherHost.equalsIgnoreCase(target.getHost())
                        || target.getRawUserInfo() != null || target.getPort() != -1) continue;
                return target.toASCIIString();
            } catch (IllegalArgumentException ignored) {
                // A broken link must not discard the rest of the feed.
            }
        }
        return null;
    }

    /** RSS names a category in its text, Atom in an attribute. */
    private static List<String> categories(Element entry) {
        return entry.children().stream().filter(child -> child.normalName().equals("category"))
                .map(child -> child.hasAttr("term") ? child.attr("term").strip() : child.text().strip())
                .filter(name -> !name.isEmpty()).toList();
    }

    /** RSS gives a name in dc:creator or author, Atom inside author. */
    private static List<String> authors(Element entry) {
        return entry.children().stream()
                .filter(child -> child.normalName().equals("dc:creator") || child.normalName().equals("author"))
                .map(child -> child(child, "name") == null ? child.text().strip() : child(child, "name").text().strip())
                .filter(name -> !name.isEmpty()).toList();
    }

    private static String title(Element entry) {
        Element title = child(entry, "title");
        return title == null ? "" : plain(title);
    }

    /** The fullest text on offer. Some feeds repeat the headline in one field and carry the report in another. */
    private static String text(Element entry) {
        String fullest = "";
        for (String field : TEXT_FIELDS) {
            Element element = child(entry, field);
            String text = element == null ? "" : plain(element);
            if (text.length() > fullest.length()) fullest = text;
        }
        return fullest;
    }

    private static Element child(Element entry, String name) {
        for (var child : entry.children()) if (child.normalName().equals(name)) return child;
        return null;
    }

    /** RSS text is escaped HTML in practice. Atom says which kind it is, and means plain text when it does not. */
    private static String plain(Element element) {
        boolean atom = element.parent() != null && element.parent().normalName().equals("entry");
        String type = element.attr("type").strip().toLowerCase(Locale.ROOT);
        String html;
        if (!element.children().isEmpty()) html = element.html(); // Atom XHTML, or RSS that left its HTML unescaped
        else if (atom && !type.contains("html")) return element.text().strip();
        else html = element.wholeText();
        var body = Jsoup.parseBodyFragment(html).body();
        body.select("script, style, figure").remove();
        body.select("a").removeIf(a -> {
            boolean teaser = a.text().strip().toLowerCase(Locale.ROOT).matches("(continue reading|read more|read the full story)\\W*");
            if (teaser) a.remove();
            return teaser;
        });
        return body.text().strip();
    }

    private static Instant publishedAt(Element entry) {
        for (String field : TIME_FIELDS) {
            Element element = child(entry, field);
            Instant time = element == null ? null : time(element.text());
            if (time != null) return time;
        }
        return null;
    }

    static Instant time(String raw) {
        String value = raw.strip();
        try {
            return OffsetDateTime.parse(value).toInstant();
        } catch (DateTimeParseException notIsoWithZone) {
            // Try the next form.
        }
        try {
            return value.length() == 10 ? LocalDate.parse(value).atStartOfDay().toInstant(ZoneOffset.UTC)
                    : LocalDateTime.parse(value).toInstant(ZoneOffset.UTC);
        } catch (DateTimeParseException notIso) {
            // Try the next form.
        }
        try {
            return LocalDate.parse(value, DAY).atStartOfDay().toInstant(ZoneOffset.UTC);
        } catch (DateTimeParseException notADay) {
            // Try the next form.
        }
        // The weekday adds nothing, and feeds sometimes get it wrong. SciDev.Net writes the zone as "GMT+0000".
        String rss = value.replaceFirst("^\\p{L}+\\.?,\\s*", "").replaceAll("\\s+", " ")
                .replaceFirst(" (?:GMT|UTC)(?=[+-]\\d)", " ");
        int space = rss.lastIndexOf(' ');
        if (space < 0) return null;
        String zone = rss.substring(space + 1);
        String offset = ZONES.getOrDefault(zone.toUpperCase(Locale.ROOT), zone.replace(":", ""));
        try {
            return OffsetDateTime.parse(rss.substring(0, space + 1) + offset, RSS_TIME).toInstant();
        } catch (DateTimeParseException unreadable) {
            return null;
        }
    }
}
