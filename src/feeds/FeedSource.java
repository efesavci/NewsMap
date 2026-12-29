package feeds;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * One publisher's official feeds. Only the .json files directly in configs/feeds are read.
 *
 * @param host          the only host whose reports are kept, also stored as the article's source
 * @param excludedPaths regular expressions for report addresses that are not news, optional
 * @param excludedCategories feed categories that are not news, such as paid content, in any letter case, optional
 * @param excludedAuthors regular expressions for bylines whose reports the publisher may not pass on, optional
 * @param excludedText regular expressions for headlines or texts that mark another outlet's work, optional
 * @param licence        set when the publisher's licence asks for the author and the licence next to its work
 * @param linkPath      replaces the start of a report's path when the feed links through another address, optional
 */
public record FeedSource(String host, List<String> feeds, List<String> excludedPaths,
                         List<String> excludedCategories, List<String> excludedAuthors, List<String> excludedText,
                         Licence licence, LinkPath linkPath) {
    public record Licence(String name, String url) {}

    public record LinkPath(String from, String to) {}

    public static final Path FOLDER = Path.of("configs/feeds");
    static final List<Path> PAUSED_FOLDERS = List.of(FOLDER.resolve("paused"), Path.of("configs/newsConfigs/paused"));

    public FeedSource {
        feeds = feeds == null ? List.of() : List.copyOf(feeds);
        excludedPaths = excludedPaths == null ? List.of() : List.copyOf(excludedPaths);
        excludedCategories = excludedCategories == null ? List.of() : List.copyOf(excludedCategories);
        excludedAuthors = excludedAuthors == null ? List.of() : List.copyOf(excludedAuthors);
        excludedText = excludedText == null ? List.of() : List.copyOf(excludedText);
    }

    boolean excludesCategory(List<String> categories) {
        return categories.stream().anyMatch(category -> excludedCategories.stream().anyMatch(category::equalsIgnoreCase));
    }

    boolean excludesText(String title, String text) {
        return excludedText.stream().map(Pattern::compile)
                .anyMatch(expression -> expression.matcher(title).find() || expression.matcher(text).find());
    }

    boolean excludesAuthor(List<String> authors) {
        return excludedAuthors.stream().map(Pattern::compile)
                .anyMatch(expression -> authors.stream().anyMatch(author -> expression.matcher(author).find()));
    }

    boolean excludes(String url) {
        String path = URI.create(url).getPath();
        return excludedPaths.stream().anyMatch(expression -> Pattern.compile(expression).matcher(path).find());
    }

    /** The report's own address, so that a report the page crawler already saved is recognised. */
    String articleUrl(String link) {
        if (linkPath == null) return link;
        String prefix = "https://" + host + linkPath.from();
        return link.startsWith(prefix) ? "https://" + host + linkPath.to() + link.substring(prefix.length()) : link;
    }

    /** Licences by host without "www.", for stored reports too, so sources that were switched off since are included. */
    public static Map<String, Licence> licences() throws IOException {
        if (!Files.isDirectory(FOLDER)) throw new IOException(FOLDER + " is missing, so licences are unknown");
        Map<String, Licence> licences = new HashMap<>();
        for (Path folder : List.of(FOLDER, FOLDER.resolve("waiting"), FOLDER.resolve("paused"))) {
            for (Path file : configs(folder)) {
                FeedSource source = new ObjectMapper().readValue(file.toFile(), FeedSource.class);
                if (source.licence() != null) licences.put(site(source.host()), source.licence());
            }
        }
        return Map.copyOf(licences);
    }

    /** Refuses to start when a paused publisher has a feed switched on, whichever folder it was paused in. */
    public static List<FeedSource> load(Path folder, List<Path> pausedFolders) throws IOException {
        Set<String> paused = new HashSet<>();
        for (Path pausedFolder : pausedFolders) {
            for (Path file : configs(pausedFolder)) {
                var json = new ObjectMapper().readTree(file.toFile());
                paused.add(site(json.has("host") ? json.path("host").asText() : URI.create(json.path("baseUrl").asText()).getHost()));
            }
        }
        List<FeedSource> sources = new ArrayList<>();
        for (Path file : configs(folder)) {
            FeedSource source = new ObjectMapper().readValue(file.toFile(), FeedSource.class);
            if (source.host() == null || source.feeds().isEmpty()) throw new IOException(file + " needs a host and at least one feed");
            if (source.licence() != null && (source.licence().name() == null || source.licence().url() == null
                    || !source.licence().url().startsWith("https://"))) throw new IOException(file + ": licence needs a name and an https url");
            for (String feed : source.feeds()) {
                URI uri = URI.create(feed);
                if (!"https".equals(uri.getScheme()) || uri.getHost() == null) throw new IOException(file + ": not an https feed: " + feed);
                if (isPaused(uri.getHost(), paused)) throw new IOException(file + ": publisher is paused: " + uri.getHost());
            }
            if (isPaused(source.host(), paused)) throw new IOException(file + ": publisher is paused: " + source.host());
            sources.add(source);
        }
        return sources;
    }

    private static boolean isPaused(String host, Set<String> paused) {
        String site = site(host);
        return paused.stream().anyMatch(p -> site.equals(p) || site.endsWith("." + p));
    }

    public static String site(String host) {
        String lower = host.toLowerCase(Locale.ROOT);
        return lower.startsWith("www.") ? lower.substring(4) : lower;
    }

    private static List<Path> configs(Path folder) throws IOException {
        if (!Files.isDirectory(folder)) return List.of();
        try (var files = Files.list(folder)) {
            return files.filter(file -> file.toString().endsWith(".json")).sorted().toList();
        }
    }
}
