package main.newsmap.web;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.Optional;
import java.util.function.Function;

/**
 * Ends sessions that outlive their account. Deleting an account invalidates the session that asked
 * for it, but the same user may be signed in elsewhere; without this check those sessions could
 * keep calling handlers that recreate the user's rows. Runs after Spring Security has restored the
 * session's authentication.
 */
@Component
public class DeletedAccountFilter extends OncePerRequestFilter {
    private final java.util.function.BiPredicate<String, HttpSession> current;

    @Autowired
    public DeletedAccountFilter(AccountStore accounts) {
        this.current = (id, session) -> session != null && accounts.version(id)
                .filter(v -> v.equals(session.getAttribute(AccountStore.VERSION))).isPresent();
    }

    DeletedAccountFilter(Function<String, Optional<?>> accountLookup) {
        this.current = (id, session) -> accountLookup.apply(id).isPresent();
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        boolean signedIn = authentication != null && authentication.isAuthenticated()
                && !(authentication instanceof AnonymousAuthenticationToken);
        if (signedIn && !current.test(authentication.getName(), request.getSession(false))) {
            SecurityContextHolder.clearContext();
            HttpSession session = request.getSession(false);
            if (session != null) session.invalidate();
            response.sendError(HttpServletResponse.SC_UNAUTHORIZED);
            return;
        }
        chain.doFilter(request, response);
    }
}
