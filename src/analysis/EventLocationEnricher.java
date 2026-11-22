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
import java.util.List;
import analysis.enrichment.OpenRouterEnricher;

/** Adds product-facing location and category fields to the persistent event projection. */
public final class EventLocationEnricher {
    private static final Path EVENTS_FILE = Path.of("embeddings-service/outputs/events.json");
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private EventLocationEnricher() {}

    public static void enrichAndSave() {
        if (Files.exists(EVENTS_FILE)) enrichAndSave(EVENTS_FILE);
    }

    public static void enrichAndSave(Path input) {

        try {
            ObjectNode feed = (ObjectNode) MAPPER.readTree(input.toFile());
            ArrayNode events = (ArrayNode) feed.path("events");
            int resolved = 0;

            for (JsonNode node : events) {
                ObjectNode event = (ObjectNode) node;
                if (input.equals(EVENTS_FILE) && "local-model".equals(event.path("locationMethod").asText())) {
                    continue;
                }
                List<ArticleDTO> articles = articlesFrom(event.path("articles"));
                GeoTagger.Location location = GeoTagger.guessLocation(articles);
                event.put("lat", location.lat());
                event.put("lon", location.lon());
                event.put("location", location.name());
                event.put("locationConfidence", location.confidence());
                event.put("locationMethod", location.method());
                event.put("category", categorize(event, articles));
                if (!"unresolved".equals(location.method())) resolved++;
            }

            if (OpenRouterEnricher.configured()) {
                try {
                    var enrichment = new OpenRouterEnricher();
                    var now = Instant.now();
                    var recent = new ArrayList<ObjectNode>();
                    for (var event : events) if (OpenRouterEnricher.recent(event, now)) recent.add((ObjectNode)event);
                    recent.sort(java.util.Comparator.comparing(event -> !"unresolved".equals(event.path("locationMethod").asText())));
                    for (var event : recent) enrichment.enrich(event);
                    System.out.println("[Enrichment] " + enrichment.summary());
                } catch (Exception error) {
                    System.err.println("[Enrichment] Could not initialize optional enrichment; local results retained.");
                }
            }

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
