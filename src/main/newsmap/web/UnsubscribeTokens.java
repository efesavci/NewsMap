package main.newsmap.web;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.Optional;

/**
 * Signs and verifies one-click unsubscribe links (RFC 8058). A token is an HMAC-SHA256 of the user
 * id under {@code newsmap.delivery.email.unsubscribe-secret}, so a link works without a login
 * session but cannot be forged for another user. Links do not expire; rotating the secret
 * invalidates every link already sent.
 */
@Component
public class UnsubscribeTokens {
    static final int MIN_SECRET_LENGTH = 32;
    private static final String PURPOSE = "newsmap-unsubscribe-v1:";

    private final byte[] secret;
    private final String baseUrl;

    public UnsubscribeTokens(
            @Value("${newsmap.delivery.email.unsubscribe-secret:}") String secret,
            @Value("${newsmap.delivery.email.unsubscribe-url:}") String unsubscribeUrl,
            @Value("${newsmap.delivery.email.app-url:http://localhost:5173}") String appUrl
    ) {
        String value = secret == null ? "" : secret.trim();
        if (!value.isEmpty() && value.length() < MIN_SECRET_LENGTH) {
            throw new IllegalArgumentException(
                    "newsmap.delivery.email.unsubscribe-secret must be at least " + MIN_SECRET_LENGTH + " characters");
        }
        this.secret = value.isEmpty() ? null : value.getBytes(StandardCharsets.UTF_8);
        String base = unsubscribeUrl == null || unsubscribeUrl.isBlank()
                ? stripTrailingSlash(appUrl) + "/api/email/unsubscribe"
                : unsubscribeUrl.trim();
        this.baseUrl = base;
    }

    /** False until a secret is configured; the email channel refuses to send without one. */
    public boolean configured() {
        return secret != null;
    }

    public String sign(String userId) {
        if (!configured()) throw new IllegalStateException("No unsubscribe secret configured");
        if (userId == null || userId.isBlank()) throw new IllegalArgumentException("userId is required");
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret, "HmacSHA256"));
            byte[] digest = mac.doFinal((PURPOSE + userId).getBytes(StandardCharsets.UTF_8));
            return Base64.getUrlEncoder().withoutPadding().encodeToString(digest);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("HmacSHA256 unavailable", e);
        }
    }

    /** Returns the user id when the token matches it, compared in constant time. */
    public Optional<String> verify(String userId, String token) {
        if (!configured() || userId == null || userId.isBlank() || token == null || token.isBlank()) {
            return Optional.empty();
        }
        byte[] expected = sign(userId).getBytes(StandardCharsets.US_ASCII);
        byte[] actual = token.trim().getBytes(StandardCharsets.US_ASCII);
        return MessageDigest.isEqual(expected, actual) ? Optional.of(userId) : Optional.empty();
    }

    /** The signed link for the List-Unsubscribe header and the email footer. */
    public String urlFor(String userId) {
        return baseUrl + (baseUrl.contains("?") ? "&" : "?")
                + "u=" + URLEncoder.encode(userId, StandardCharsets.UTF_8)
                + "&t=" + sign(userId);
    }

    private static String stripTrailingSlash(String url) {
        String value = url == null ? "" : url.trim();
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        return value;
    }
}
