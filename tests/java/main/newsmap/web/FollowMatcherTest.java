package main.newsmap.web;

import com.fasterxml.jackson.databind.ObjectMapper;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class FollowMatcherTest {
    private static boolean follows(String saved, String location) throws Exception {
        var mapper = new ObjectMapper();
        var event = mapper.treeToValue(mapper.createObjectNode().put("id", "e").put("location", location), EventDTO.class);
        return FollowMatcher.matches(event, "LOCATION", saved);
    }

    @Test void savedShortCountryNamesStillMatch() throws Exception {
        assertTrue(follows("London, UK", "London, United Kingdom"));
        assertTrue(follows("San Francisco, USA", "San Francisco, United States"));
        assertFalse(follows("London, UK", "London, Canada"));
    }

    @Test void countryFollowStillIncludesItsCities() throws Exception {
        assertTrue(follows("Spain", "Barcelona, Spain"));
        assertTrue(follows("Spain", "Spain"));
        assertFalse(follows("Spain", "Lisbon, Portugal"));
    }
}
