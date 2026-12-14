package main.newsmap.web;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;
import main.newsmap.web.dto.AuthDTO.AccountDTO;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.CacheControl;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.security.Principal;
import java.time.Clock;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * V3.5 data rights for the signed-in user: download everything stored about them, or delete it.
 * Both act only on the session's own user id; there is no user id parameter to tamper with.
 */
@RestController
@RequestMapping("/api/account")
public class AccountDataController {
    public static final String EXPORT_FORMAT = "newsmap-account-export-v1";

    private final AccountStore accounts;
    private final AccountDataStore data;
    private final PasswordEncoder passwordEncoder;
    private final Clock clock;

    @Autowired
    public AccountDataController(AccountStore accounts, AccountDataStore data, PasswordEncoder passwordEncoder) {
        this(accounts, data, passwordEncoder, Clock.systemUTC());
    }

    AccountDataController(AccountStore accounts, AccountDataStore data, PasswordEncoder passwordEncoder, Clock clock) {
        this.accounts = accounts;
        this.data = data;
        this.passwordEncoder = passwordEncoder;
        this.clock = clock;
    }

    public record DeleteAccountRequest(String password) {}

    @GetMapping(value = "/export", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<Map<String, Object>> export(Principal principal) {
        String userId = signedIn(principal);
        Instant now = clock.instant();
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("format", EXPORT_FORMAT);
        body.put("exportedAt", now.toString());
        body.put("userId", userId);
        body.put("data", data.export(userId));
        String filename = "newsmap-export-" + now.toString().substring(0, 10) + ".json";
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore())
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.attachment().filename(filename).build().toString())
                .contentType(MediaType.APPLICATION_JSON)
                .body(body);
    }

    /** Requires the current password so a hijacked or unattended session cannot erase the account. */
    @DeleteMapping
    public ResponseEntity<Void> delete(
            @RequestBody(required = false) DeleteAccountRequest request,
            Principal principal,
            HttpServletRequest servletRequest
    ) {
        String userId = signedIn(principal);
        AccountDTO account = accounts.findByUserId(userId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "No account for this session"));
        String password = request == null ? null : request.password();
        boolean confirmed = password != null && accounts.authenticate(account.email(), password, passwordEncoder)
                .filter(match -> match.userId().equals(userId))
                .isPresent();
        if (!confirmed) throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Password is incorrect");

        data.delete(userId);
        SecurityContextHolder.clearContext();
        HttpSession session = servletRequest.getSession(false);
        if (session != null) session.invalidate();
        return ResponseEntity.noContent().build();
    }

    private static String signedIn(Principal principal) {
        if (principal == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        return principal.getName();
    }
}
