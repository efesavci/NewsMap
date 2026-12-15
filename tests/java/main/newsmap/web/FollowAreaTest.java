package main.newsmap.web;

import main.newsmap.web.dto.EventFeedDTO.EventDTO;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class FollowAreaTest {
    private EventDTO pin(double lat, String scope) {
        return new EventDTO("id","title","ACTIVE",null,null,null,null,1,1,lat,-179.95,
                "place",null,"local",null,null,null,null,null,null,scope,null);
    }

    @Test void matchesAcrossDateLine() {
        String area = "25 km @ 10.0000,179.9500";
        assertTrue(FollowMatcher.matches(pin(10,"CITY"),"AREA",area));
        assertFalse(FollowMatcher.matches(pin(11,"CITY"),"AREA",area));
        assertFalse(FollowMatcher.matches(pin(10,"COUNTRY"),"AREA",area));
        assertThrows(IllegalArgumentException.class, () -> FollowArea.parse("25 km @ 91.0000,179.9500"));
        assertThrows(IllegalArgumentException.class, () -> FollowArea.parse("500 km @ 10.0000,179.9500"));
    }
}
