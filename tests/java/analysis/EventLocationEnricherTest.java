package analysis;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class EventLocationEnricherTest {
    private static final ObjectMapper JSON = new ObjectMapper();

    private static ObjectNode event(String method, String scope, String location, int articles) {
        var event = JSON.createObjectNode().put("id", "e").put("articleCount", articles).put("category", "OTHER")
                .put("lat", 1.0).put("lon", 2.0).put("location", location).put("locationMethod", method);
        if (scope != null) event.put("locationScope", scope);
        return event;
    }

    @Test void olderModelPlacementSurvivesARebuiltProjection() {
        var published = event("local-model", "CITY", "Abuja, Nigeria", 2).put("category", "CRIME");
        published.putArray("tags").add("theft");
        var rebuilt = event("geonames", "COUNTRY", "Nigeria", 3);
        rebuilt.putArray("locationEvidence").addObject().put("quote", "in Nigeria");
        EventLocationEnricher.keepModelPlacement(rebuilt, published);
        assertEquals("Abuja, Nigeria", rebuilt.path("location").asText());
        assertEquals("local-model", rebuilt.path("locationMethod").asText());
        assertEquals("CRIME", rebuilt.path("category").asText());
        assertEquals("theft", rebuilt.path("tags").get(0).asText());
        assertFalse(rebuilt.has("locationEvidence"), "Evidence for the replaced place must not remain");
        assertEquals(3, rebuilt.path("articleCount").asInt());
    }

    @Test void newReportsCanPlaceAnEventTheModelFoundUnclear() {
        var unclear = event("local-model", "UNKNOWN", "Location unclear", 1);
        var grown = event("geonames", "CITY", "Lima, Peru", 2);
        EventLocationEnricher.keepModelPlacement(grown, unclear);
        assertEquals("Lima, Peru", grown.path("location").asText());
        var unchanged = event("geonames", "CITY", "Lima, Peru", 1);
        EventLocationEnricher.keepModelPlacement(unchanged, unclear);
        assertEquals("Location unclear", unchanged.path("location").asText());
    }

    @Test void ruleBasedPlacementsAreNotCarriedOver() {
        var rebuilt = event("geonames", "CITY", "Lima, Peru", 1);
        EventLocationEnricher.keepModelPlacement(rebuilt, event("local", null, "London, UK", 1));
        EventLocationEnricher.keepModelPlacement(rebuilt, null);
        assertEquals("Lima, Peru", rebuilt.path("location").asText());
    }
}
