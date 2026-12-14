package main.newsmap.web;

import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.http.HttpStatus;

import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class UnsubscribeControllerTest {
    @TempDir Path directory;
    private PersonalizationStore store;
    private UnsubscribeTokens tokens;
    private UnsubscribeController controller;

    @BeforeEach void setUp() {
        store = new PersonalizationStore(directory.resolve("personalization.db"));
        tokens = new UnsubscribeTokens(EmailDeliveryChannelTest.SECRET, "", "https://newsmap.example");
        controller = new UnsubscribeController(store, tokens);
        for (String user : new String[] {"alice", "bob"}) {
            store.updateNotificationPreferences(user, new NotificationPreferencesRequest(
                    true, "HIGH", true, "23:00", "07:00", "America/New_York"));
        }
    }

    @Test void getOnlyConfirmsAndChangesNothing() {
        var response = controller.confirm("alice", tokens.sign("alice"));
        assertEquals(HttpStatus.OK, response.getStatusCode());
        assertTrue(response.getBody().contains("<form method=\"post\" action=\"/api/email/unsubscribe\">"));
        assertTrue(response.getBody().contains("value=\"" + tokens.sign("alice") + "\""));
        assertEquals("no-store", response.getHeaders().getCacheControl());
        assertEquals("no-referrer", response.getHeaders().getFirst("Referrer-Policy"));
        assertTrue(store.getNotificationPreferences("alice").deliveryEnabled());
    }

    @Test void oneClickPostTurnsOffEmailAndKeepsOtherSettings() {
        var response = controller.unsubscribe("alice", tokens.sign("alice"));
        assertEquals(HttpStatus.OK, response.getStatusCode());
        var alice = store.getNotificationPreferences("alice");
        assertFalse(alice.deliveryEnabled());
        assertEquals("HIGH", alice.minimumPriority());
        assertTrue(alice.quietHoursEnabled());
        assertEquals("23:00", alice.quietStart());
        assertEquals("07:00", alice.quietEnd());
        assertEquals("America/New_York", alice.timezone());
        assertTrue(store.getNotificationPreferences("bob").deliveryEnabled(), "other users are untouched");

        assertEquals(HttpStatus.OK, controller.unsubscribe("alice", tokens.sign("alice")).getStatusCode(),
                "repeating the one-click POST is harmless");
        assertFalse(store.getNotificationPreferences("alice").deliveryEnabled());
    }

    @Test void forgedOrMissingTokensAreRejected() {
        String aliceToken = tokens.sign("alice");
        assertEquals(HttpStatus.BAD_REQUEST, controller.unsubscribe("bob", aliceToken).getStatusCode());
        assertEquals(HttpStatus.BAD_REQUEST, controller.unsubscribe("bob", null).getStatusCode());
        assertEquals(HttpStatus.BAD_REQUEST, controller.confirm("bob", "forged").getStatusCode());
        assertTrue(store.getNotificationPreferences("bob").deliveryEnabled());
    }

    @Test void pageEscapesTheUserId() {
        String user = "eve\"><script>";
        var response = controller.confirm(user, tokens.sign(user));
        assertFalse(response.getBody().contains("<script>"));
        assertTrue(response.getBody().contains("eve&quot;&gt;&lt;script&gt;"));
    }
}
