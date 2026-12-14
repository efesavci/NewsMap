package main.newsmap.web;

import org.junit.jupiter.api.Test;

import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;

class UnsubscribeTokensTest {
    private static final String SECRET = EmailDeliveryChannelTest.SECRET;

    @Test void tokensVerifyOnlyForTheirOwnUser() {
        var tokens = new UnsubscribeTokens(SECRET, "", "https://newsmap.example");
        String token = tokens.sign("alice");
        assertEquals(token, tokens.sign("alice"), "signing is deterministic");
        assertFalse(token.contains("=") || token.contains("+") || token.contains("/"), "URL-safe without padding");
        assertEquals(Optional.of("alice"), tokens.verify("alice", token));
        assertEquals(Optional.empty(), tokens.verify("bob", token));
        assertEquals(Optional.empty(), tokens.verify("alice", token.substring(1)));
        String tampered = token.substring(0, token.length() - 1) + (token.endsWith("A") ? "B" : "A");
        assertEquals(Optional.empty(), tokens.verify("alice", tampered));
        assertEquals(Optional.empty(), tokens.verify("alice", null));
        assertEquals(Optional.empty(), tokens.verify(null, token));
    }

    @Test void aDifferentSecretInvalidatesOldLinks() {
        String token = new UnsubscribeTokens(SECRET, "", "https://newsmap.example").sign("alice");
        var rotated = new UnsubscribeTokens(SECRET + "-rotated", "", "https://newsmap.example");
        assertEquals(Optional.empty(), rotated.verify("alice", token));
    }

    @Test void withoutASecretNothingSignsOrVerifies() {
        var tokens = new UnsubscribeTokens("  ", "", "https://newsmap.example");
        assertFalse(tokens.configured());
        assertThrows(IllegalStateException.class, () -> tokens.sign("alice"));
        assertEquals(Optional.empty(), tokens.verify("alice", "anything"));
    }

    @Test void rejectsShortSecrets() {
        assertThrows(IllegalArgumentException.class, () -> new UnsubscribeTokens("too-short", "", "https://newsmap.example"));
    }

    @Test void buildsEncodedUrlsFromTheAppOrAnExplicitUrl() {
        var fromApp = new UnsubscribeTokens(SECRET, "", "https://newsmap.example//");
        assertEquals("https://newsmap.example/api/email/unsubscribe?u=a+b%26c&t=" + fromApp.sign("a b&c"),
                fromApp.urlFor("a b&c"));
        var explicit = new UnsubscribeTokens(SECRET, "https://api.newsmap.example/api/email/unsubscribe?src=mail", "");
        assertEquals("https://api.newsmap.example/api/email/unsubscribe?src=mail&u=alice&t=" + explicit.sign("alice"),
                explicit.urlFor("alice"));
    }
}
