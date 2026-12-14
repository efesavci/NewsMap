package main.newsmap.web;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;
import main.newsmap.web.AccountDataController.DeleteAccountRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

import java.lang.reflect.Proxy;
import java.nio.file.Path;
import java.security.Principal;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.junit.jupiter.api.Assertions.*;

class AccountDataControllerTest {
    @TempDir Path directory;
    Path personalization;
    Path quality;
    AccountDataController controller;
    final AtomicBoolean invalidated = new AtomicBoolean();

    @BeforeEach void setUp() throws Exception {
        personalization = directory.resolve("personalization.db");
        quality = directory.resolve("event-quality.db");
        AccountDataStoreTest.seed(personalization, quality, "alice", "alice@example.com");
        AccountDataStoreTest.seed(personalization, quality, "bob", "bob@example.com");
        controller = new AccountDataController(new AccountStore(personalization),
                new AccountDataStore(List.of(personalization, quality)), new BCryptPasswordEncoder(4),
                Clock.fixed(Instant.parse("2026-12-14T18:30:00Z"), ZoneOffset.UTC));
    }

    private static Principal as(String userId) {
        return () -> userId;
    }

    private HttpServletRequest request() {
        HttpSession session = (HttpSession) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[] {HttpSession.class}, (proxy, method, args) -> {
                    if (method.getName().equals("invalidate")) invalidated.set(true);
                    return null;
                });
        return (HttpServletRequest) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[] {HttpServletRequest.class}, (proxy, method, args) ->
                        method.getName().equals("getSession") ? session : null);
    }

    @Test void exportIsADownloadOfTheSessionUsersData() {
        var response = controller.export(as("alice"));
        assertEquals(HttpStatus.OK, response.getStatusCode());
        assertEquals("attachment; filename=\"newsmap-export-2026-12-14.json\"",
                response.getHeaders().getFirst("Content-Disposition"));
        assertEquals("no-store", response.getHeaders().getCacheControl());
        Map<String, Object> body = response.getBody();
        assertEquals(AccountDataController.EXPORT_FORMAT, body.get("format"));
        assertEquals("2026-12-14T18:30:00Z", body.get("exportedAt"));
        assertEquals("alice", body.get("userId"));
        assertFalse(body.toString().contains("bob"));
        assertFalse(body.toString().contains("password_hash"));
        assertFalse(body.toString().contains("$2a$"), "no bcrypt hash in the export");
    }

    @Test void signedOutRequestsAreRejected() {
        var error = assertThrows(ResponseStatusException.class, () -> controller.export(null));
        assertEquals(HttpStatus.UNAUTHORIZED, error.getStatusCode());
        error = assertThrows(ResponseStatusException.class,
                () -> controller.delete(new DeleteAccountRequest("correct horse battery"), null, request()));
        assertEquals(HttpStatus.UNAUTHORIZED, error.getStatusCode());
    }

    @Test void deleteNeedsTheCurrentPassword() throws Exception {
        for (var body : new DeleteAccountRequest[] {null, new DeleteAccountRequest(null),
                new DeleteAccountRequest("wrong password")}) {
            var error = assertThrows(ResponseStatusException.class, () -> controller.delete(body, as("alice"), request()));
            assertEquals(HttpStatus.FORBIDDEN, error.getStatusCode());
        }
        // A session whose account is gone cannot delete anything.
        var error = assertThrows(ResponseStatusException.class,
                () -> controller.delete(new DeleteAccountRequest("correct horse battery"), as("nobody"), request()));
        assertEquals(HttpStatus.NOT_FOUND, error.getStatusCode());
        assertFalse(invalidated.get());
        assertTrue(AccountDataStoreTest.rowsFor(personalization, "alice") > 0);
    }

    @Test void deleteErasesTheAccountAndEndsTheSession() throws Exception {
        long bob = AccountDataStoreTest.rowsFor(personalization, "bob");
        var response = controller.delete(new DeleteAccountRequest("correct horse battery"), as("alice"), request());
        assertEquals(HttpStatus.NO_CONTENT, response.getStatusCode());
        assertTrue(invalidated.get());
        assertEquals(0, AccountDataStoreTest.rowsFor(personalization, "alice"));
        assertEquals(0, AccountDataStoreTest.rowsFor(quality, "alice"));
        assertEquals(bob, AccountDataStoreTest.rowsFor(personalization, "bob"));
        assertTrue(new AccountStore(personalization).authenticate("alice@example.com", "correct horse battery",
                new BCryptPasswordEncoder(4)).isEmpty(), "the old login no longer works");
    }
}
