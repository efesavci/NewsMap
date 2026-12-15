package main.newsmap.web;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;
import main.newsmap.web.dto.AuthDTO.AccountDTO;
import main.newsmap.web.dto.AuthDTO.LoginRequest;
import main.newsmap.web.dto.AuthDTO.SignupRequest;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.security.Principal;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/auth")
public class AuthController {
    private final AccountStore accounts;
    private final PasswordEncoder passwordEncoder;

    public AuthController(AccountStore accounts, PasswordEncoder passwordEncoder) {
        this.accounts = accounts;
        this.passwordEncoder = passwordEncoder;
    }

    @GetMapping("/csrf")
    public Map<String, String> csrf(CsrfToken token) {
        return Map.of("headerName", token.getHeaderName(), "token", token.getToken());
    }

    @PostMapping("/signup")
    @ResponseStatus(HttpStatus.CREATED)
    public AccountDTO signup(@RequestBody SignupRequest request, HttpServletRequest servletRequest) {
        if (request == null) throw new IllegalArgumentException("Account details are required");
        AccountDTO account = accounts.signup(
                request.email(), request.password(), request.displayName(), passwordEncoder
        );
        establishSession(account.userId(), servletRequest);
        return account;
    }

    @PostMapping("/login")
    public AccountDTO login(@RequestBody LoginRequest request, HttpServletRequest servletRequest) {
        if (request == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Invalid email or password");
        // Keep password verification and the session version together on the single backend.
        synchronized (accounts) {
            AccountDTO account = accounts.authenticate(request.email(), request.password(), passwordEncoder)
                    .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Invalid email or password"));
            establishSession(account.userId(), servletRequest);
            return account;
        }
    }

    @PostMapping("/logout")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void logout(HttpServletRequest request) {
        SecurityContextHolder.clearContext();
        HttpSession session = request.getSession(false);
        if (session != null) session.invalidate();
    }

    public record PasswordEdit(String currentPassword, String newPassword) {
        @Override public String toString() { return "PasswordEdit[redacted]"; }
    }

    @PostMapping("/password")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void changePassword(Principal principal, @RequestBody PasswordEdit edit, HttpServletRequest request) {
        if (principal == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        try {
            if (edit == null || !accounts.changePassword(principal.getName(), edit.currentPassword(),
                    edit.newPassword(), passwordEncoder)) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        } catch (IllegalArgumentException invalid) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        }
        logout(request);
    }

    @PostMapping("/logout-all")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void logoutAll(Principal principal, HttpServletRequest request) {
        if (principal == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        accounts.signOutEverywhere(principal.getName());
        logout(request);
    }

    public record ProfileEdit(String displayName) {}

    @PostMapping("/profile")
    public AccountDTO editProfile(Principal principal, @RequestBody ProfileEdit edit) {
        if (principal == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        try {
            return accounts.rename(principal.getName(), edit == null ? null : edit.displayName())
                    .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
        } catch (IllegalArgumentException invalid) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, invalid.getMessage());
        }
    }

    @GetMapping("/me")
    public AccountDTO me(Principal principal) {
        if (principal == null) throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        return accounts.findByUserId(principal.getName())
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
    }

    private void establishSession(String userId, HttpServletRequest request) {
        Authentication authentication = new UsernamePasswordAuthenticationToken(
                userId, null, List.of(new SimpleGrantedAuthority("ROLE_USER"))
        );
        SecurityContext context = SecurityContextHolder.createEmptyContext();
        context.setAuthentication(authentication);
        SecurityContextHolder.setContext(context);
        request.getSession(true).setAttribute(
                HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY, context
        );
        request.getSession().setAttribute(AccountStore.VERSION, accounts.version(userId).orElseThrow());
        request.changeSessionId();
    }
}
