package analysis;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import main.newsmap.web.dto.HotspotDTO.ArticleDTO;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import analysis.enrichment.OpenRouterEnricher;

/**
 * Publishes the event projection with categories and any model-made placements.
 * Base locations are written beforehand by embedding_service.cli.locate_events.
 */
public final class EventLocationEnricher {
    private static final Path EVENTS_FILE = Path.of("embeddings-service/outputs/events.json");
    private static final ObjectMapper MAPPER = new ObjectMapper();

    /** Fields a model placement owns, kept together when it is carried between runs. */
    private static final List<String> MODEL_FIELDS = List.of("lat", "lon", "location", "locationScope",
            "locationConfidence", "locationMethod", "locationEvidence", "category", "tags");

    private EventLocationEnricher() {}

    public static void enrichAndSave() {
        if (Files.exists(EVENTS_FILE)) enrichAndSave(EVENTS_FILE);
    }

    public static void enrichAndSave(Path input) {

        try {
            ObjectNode feed = (ObjectNode) MAPPER.readTree(input.toFile());
            ArrayNode events = (ArrayNode) feed.path("events");
            Map<String, JsonNode> published = input.equals(EVENTS_FILE) ? Map.of() : publishedEvents();

            for (JsonNode node : events) {
                ObjectNode event = (ObjectNode) node;
                if (placedByModel(event)) continue;
                List<ArticleDTO> articles = articlesFrom(event.path("articles"));
                if (!resolved(event)) {
                    GeoTagger.Location fallback = GeoTagger.geminiFallback(articles);
                    if (fallback != null) apply(event, fallback);
                    else markUnresolved(event);
                }
                event.put("category", categorize(event, articles));
                keepModelPlacement(event, published.get(event.path("id").asText()));
            }

            if (OpenRouterEnricher.configured()) {
                try {
                    var enrichment = new OpenRouterEnricher();
                    var now = Instant.now();
                    var recent = new ArrayList<ObjectNode>();
                    for (var event : events) {
                        if (OpenRouterEnricher.recent(event, now)) recent.add((ObjectNode) event);
                        else if (!placedByModel(event)) enrichment.applyCached((ObjectNode) event);
                    }
                    recent.sort(java.util.Comparator.comparing(EventLocationEnricher::resolved));
                    for (var event : recent) enrichment.enrich(event);
                    System.out.println("[Enrichment] " + enrichment.summary());
                } catch (Exception error) {
                    System.err.println("[Enrichment] Could not initialize optional enrichment; local results retained.");
                }
            }

            int resolved = 0;
            for (JsonNode event : events) if (resolved(event)) resolved++;
            feed.put("locationGeneratedAt", Instant.now().toString());
            Path temporary = EVENTS_FILE.resolveSibling(EVENTS_FILE.getFileName() + ".tmp");
            MAPPER.writerWithDefaultPrettyPrinter().writeValue(temporary.toFile(), feed);
            try {
                Files.move(temporary, EVENTS_FILE, StandardCopyOption.REPLACE_EXISTING,
                        StandardCopyOption.ATOMIC_MOVE);
            } catch (IOException unsupportedAtomicMove) {
                Files.move(temporary, EVENTS_FILE, StandardCopyOption.REPLACE_EXISTING);
            }
            System.out.printf("[EventLocationEnricher] Resolved %d/%d persistent events.%n",
                    resolved, events.size());
        } catch (Exception e) {
            throw new IllegalStateException("Could not enrich persistent events", e);
        }
    }

    private static boolean resolved(JsonNode event) {
        String method = event.path("locationMethod").asText();
        return !method.isEmpty() && !"unresolved".equals(method);
    }

    private static boolean placedByModel(JsonNode event) {
        String method = event.path("locationMethod").asText();
        return "local-model".equals(method) || "openrouter".equals(method);
    }

    private static void apply(ObjectNode event, GeoTagger.Location location) {
        event.put("lat", location.lat());
        event.put("lon", location.lon());
        event.put("location", location.name());
        event.put("locationConfidence", location.confidence());
        event.put("locationMethod", location.method());
    }

    private static void markUnresolved(ObjectNode event) {
        event.put("lat", 0.0);
        event.put("lon", 0.0);
        event.put("location", "Global / Unresolved");
        event.putNull("locationConfidence");
        event.put("locationMethod", "unresolved");
    }

    private static Map<String, JsonNode> publishedEvents() {
        Map<String, JsonNode> byId = new HashMap<>();
        if (!Files.exists(EVENTS_FILE)) return byId;
        try {
            for (JsonNode event : MAPPER.readTree(EVENTS_FILE.toFile()).path("events")) {
                byId.put(event.path("id").asText(), event);
            }
        } catch (IOException unreadable) {
            System.err.println("[EventLocationEnricher] Could not read earlier placements: " + unreadable.getMessage());
        }
        return byId;
    }

    /**
     * Matching rebuilds the projection on every run, while the model only covers recent events
     * and may be offline. Without this, its earlier placements would be lost.
     */
    static void keepModelPlacement(ObjectNode event, JsonNode published) {
        if (published == null || !placedByModel(published)) return;
        // New reports can settle a place the model could not find, so only an unchanged event stays unclear.
        if ("UNKNOWN".equals(published.path("locationScope").asText())
                && published.path("articleCount").asInt() != event.path("articleCount").asInt()) return;
        for (String field : MODEL_FIELDS) {
            if (published.has(field)) event.set(field, published.get(field).deepCopy());
            else event.remove(field);
        }
    }

    private static List<ArticleDTO> articlesFrom(JsonNode articlesNode) {
        List<ArticleDTO> articles = new ArrayList<>();
        for (JsonNode article : articlesNode) {
            long timestamp;
            try {
                timestamp = Instant.parse(article.path("publishTime").asText()).toEpochMilli();
            } catch (Exception ignored) {
                timestamp = 0;
            }
            articles.add(new ArticleDTO(
                    article.path("title").asText(),
                    article.path("source").asText(),
                    article.path("url").asText(null),
                    timestamp
            ));
        }
        return articles;
    }

    private static String categorize(JsonNode event, List<ArticleDTO> articles) {
        var headlines = new ArrayList<String>();
        headlines.add(event.path("title").asText());
        articles.forEach(article -> headlines.add(article.title()));
        return ClusterTopics.classify(headlines).name();
    }
}
