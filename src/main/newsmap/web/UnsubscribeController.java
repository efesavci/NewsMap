package main.newsmap.web;

import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationPreferencesRequest;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.util.HtmlUtils;

import java.util.Optional;

/**
 * One-click email unsubscribe (RFC 8058). Mail clients POST {@code List-Unsubscribe=One-Click} to
 * the signed URL from the List-Unsubscribe header; the signature replaces a login session, so this
 * path is public and exempt from CSRF. GET only shows a confirmation form, because link scanners
 * and previews fetch URLs without the user's intent.
 */
@RestController
@RequestMapping(UnsubscribeController.PATH)
public class UnsubscribeController {
    public static final String PATH = "/api/email/unsubscribe";

    private final PersonalizationStore store;
    private final UnsubscribeTokens tokens;

    public UnsubscribeController(PersonalizationStore store, UnsubscribeTokens tokens) {
        this.store = store;
        this.tokens = tokens;
    }

    @GetMapping(produces = MediaType.TEXT_HTML_VALUE)
    public ResponseEntity<String> confirm(
            @RequestParam(name = "u", required = false) String userId,
            @RequestParam(name = "t", required = false) String token
    ) {
        if (tokens.verify(userId, token).isEmpty()) return invalid();
        String form = """
                <p>You'll stop getting NewsMap update emails. In-app updates are not affected.</p>
                <form method="post" action="%s">
                  <input type="hidden" name="u" value="%s">
                  <input type="hidden" name="t" value="%s">
                  <button type="submit">Unsubscribe</button>
                </form>
                """.formatted(PATH, HtmlUtils.htmlEscape(userId), HtmlUtils.htmlEscape(token));
        return page(HttpStatus.OK, "Stop NewsMap emails?", form);
    }

    @PostMapping(produces = MediaType.TEXT_HTML_VALUE)
    public ResponseEntity<String> unsubscribe(
            @RequestParam(name = "u", required = false) String userId,
            @RequestParam(name = "t", required = false) String token
    ) {
        Optional<String> verified = tokens.verify(userId, token);
        if (verified.isEmpty()) return invalid();
        disableEmail(verified.get());
        return page(HttpStatus.OK, "You're unsubscribed",
                "<p>NewsMap won't email you updates anymore. You can turn emails back on in the app's update settings.</p>");
    }

    /** Idempotent: keeps every other preference and only turns delivery off. */
    void disableEmail(String userId) {
        NotificationPreferencesDTO current = store.getNotificationPreferences(userId);
        if (!current.deliveryEnabled()) return;
        store.updateNotificationPreferences(userId, new NotificationPreferencesRequest(
                false,
                current.minimumPriority(),
                current.quietHoursEnabled(),
                current.quietStart(),
                current.quietEnd(),
                current.timezone()
        ));
    }

    private ResponseEntity<String> invalid() {
        return page(HttpStatus.BAD_REQUEST, "This link doesn't work",
                "<p>The unsubscribe link is invalid or out of date. You can turn off emails in the app's update settings.</p>");
    }

    private static ResponseEntity<String> page(HttpStatus status, String title, String body) {
        String html = """
                <!DOCTYPE html>
                <html lang="en"><head><meta charset="utf-8">
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <meta name="robots" content="noindex">
                <title>%s · NewsMap</title></head>
                <body style="font-family: system-ui, sans-serif; max-width: 32rem; margin: 4rem auto; padding: 0 1rem;">
                <h1>%s</h1>
                %s
                </body></html>
                """.formatted(title, title, body);
        return ResponseEntity.status(status)
                .cacheControl(CacheControl.noStore())
                .header("Referrer-Policy", "no-referrer")
                .contentType(MediaType.TEXT_HTML)
                .body(html);
    }
}
