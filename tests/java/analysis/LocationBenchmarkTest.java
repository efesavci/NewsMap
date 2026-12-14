package analysis;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import main.newsmap.web.dto.HotspotDTO.ArticleDTO;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * NM-011 location benchmark. Scores the free local GeoTagger heuristic against the labeled
 * events shared with the Python matching benchmark. It never calls Gemini or the geocache, so
 * results are repeatable. Writes target/benchmark/location-report.md and fails on regression.
 */
class LocationBenchmarkTest {
    private static final Path FIXTURE = Path.of("embeddings-service/benchmarks/nm-011/events.json");
    private static final Path BASELINE = Path.of("embeddings-service/benchmarks/nm-011/location-baseline.json");
    private static final Path REPORT = Path.of("target/benchmark/location-report.md");
    /** Mirrors GeoTagger.LOCAL_CONFIDENCE_THRESHOLD: below it the event is shown as unresolved. */
    private static final double RESOLVED_CONFIDENCE = 0.70;

    enum Outcome { CORRECT, COARSE, WRONG_PLACE, MISSED, SPURIOUS, CORRECTLY_UNRESOLVED }

    record Row(String key, String expected, String predicted, double confidence, Double distanceKm, Outcome outcome) {}

    @Test
    void localGeotaggerMeetsBaseline() throws Exception {
        var mapper = new ObjectMapper();
        JsonNode fixture = mapper.readTree(FIXTURE.toFile());
        Method heuristic = GeoTagger.class.getDeclaredMethod("guessLocationHeuristic", List.class);
        heuristic.setAccessible(true);

        List<Row> rows = new ArrayList<>();
        for (JsonNode event : fixture.path("events")) {
            List<ArticleDTO> articles = new ArrayList<>();
            for (JsonNode article : event.path("articles")) {
                articles.add(new ArticleDTO(article.path("title").asText(), article.path("source").asText(),
                        null, Instant.parse(article.path("publishedAt").asText()).toEpochMilli()));
            }
            var location = (GeoTagger.Location) heuristic.invoke(null, articles);
            rows.add(score(event.path("key").asText(), event.path("location"), location));
        }

        Map<Outcome, Integer> counts = new LinkedHashMap<>();
        for (Outcome outcome : Outcome.values()) counts.put(outcome, 0);
        rows.forEach(row -> counts.merge(row.outcome(), 1, Integer::sum));
        String report = report(rows, counts);
        Files.createDirectories(REPORT.getParent());
        Files.writeString(REPORT, report);
        System.out.println(report);

        JsonNode baseline = mapper.readTree(BASELINE.toFile());
        int errors = counts.get(Outcome.WRONG_PLACE) + counts.get(Outcome.SPURIOUS);
        assertTrue(counts.get(Outcome.CORRECT) >= baseline.path("minCorrect").asInt(),
                "Fewer exact locations than the recorded baseline; see " + REPORT);
        assertTrue(errors <= baseline.path("maxWrongOrSpurious").asInt(),
                "More confidently wrong locations than the recorded baseline; see " + REPORT);
    }

    static Row score(String key, JsonNode truth, GeoTagger.Location predicted) {
        boolean resolved = !"unresolved".equals(predicted.method()) && predicted.confidence() >= RESOLVED_CONFIDENCE;
        String shown = resolved ? predicted.name() : "unresolved";
        if (truth.isMissingNode() || truth.isNull()) {
            return new Row(key, "none", shown, predicted.confidence(), null,
                    resolved ? Outcome.SPURIOUS : Outcome.CORRECTLY_UNRESOLVED);
        }
        String expected = truth.path("name").asText();
        if (!resolved) return new Row(key, expected, shown, predicted.confidence(), null, Outcome.MISSED);
        double distance = haversineKm(truth.path("lat").asDouble(), truth.path("lon").asDouble(),
                predicted.lat(), predicted.lon());
        Outcome outcome;
        if (distance <= truth.path("toleranceKm").asDouble(75)) {
            outcome = Outcome.CORRECT;
        } else {
            outcome = Outcome.WRONG_PLACE;
            for (JsonNode coarse : truth.path("coarseNames")) {
                if (coarse.asText().equalsIgnoreCase(predicted.name())) outcome = Outcome.COARSE;
            }
        }
        return new Row(key, expected, shown, predicted.confidence(), distance, outcome);
    }

    static double haversineKm(double lat1, double lon1, double lat2, double lon2) {
        double dLat = Math.toRadians(lat2 - lat1), dLon = Math.toRadians(lon2 - lon1);
        double a = Math.pow(Math.sin(dLat / 2), 2)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2)) * Math.pow(Math.sin(dLon / 2), 2);
        return 6371 * 2 * Math.asin(Math.sqrt(a));
    }

    private static String report(List<Row> rows, Map<Outcome, Integer> counts) {
        var out = new StringBuilder("# Location benchmark (local GeoTagger heuristic)\n\n");
        out.append(rows.size()).append(" labeled events. An event counts as resolved at confidence ")
                .append(RESOLVED_CONFIDENCE).append(" or above, as in GeoTagger.\n\n| Outcome | Events |\n| --- | --- |\n");
        counts.forEach((outcome, count) -> out.append("| ").append(outcome.name().toLowerCase(Locale.ROOT).replace('_', ' '))
                .append(" | ").append(count).append(" |\n"));
        out.append("\n| Event | Expected | Shown | Confidence | Error km | Outcome |\n| --- | --- | --- | --- | --- | --- |\n");
        for (Row row : rows) {
            out.append(String.format(Locale.ROOT, "| %s | %s | %s | %.2f | %s | %s |%n", row.key(), row.expected(),
                    row.predicted(), row.confidence(), row.distanceKm() == null ? "" : String.format(Locale.ROOT, "%.0f", row.distanceKm()),
                    row.outcome().name().toLowerCase(Locale.ROOT).replace('_', ' ')));
        }
        return out.toString();
    }
}
