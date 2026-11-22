package analysis;

import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static main.newsmap.model.HotspotCategory.*;

class ClusterTopicsTest {
    @Test void labelsTheDevelopmentAcrossHeadlines() {
        assertEquals(CRIME, ClusterTopics.classify(List.of("Theft at a hospital in Abuja")));
        assertEquals(TECHNOLOGY, ClusterTopics.classify(List.of("Ukraine opens chip design center")));
        assertEquals(ENVIRONMENT, ClusterTopics.classify(List.of("Floods hit farms", "Residents evacuated")));
        assertEquals(WAR, ClusterTopics.classify(List.of("Ceasefire talks resume in Doha")));
        assertEquals(OTHER, ClusterTopics.classify(List.of("Award for artist in Iran")));
    }
}
