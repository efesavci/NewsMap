package main.newsmap.web;

import jakarta.servlet.FilterChain;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

import java.lang.reflect.Proxy;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class DeletedAccountFilterTest {
    final AtomicBoolean invalidated = new AtomicBoolean();
    final AtomicInteger error = new AtomicInteger();
    final AtomicBoolean passed = new AtomicBoolean();
    final DeletedAccountFilter filter = new DeletedAccountFilter(
            userId -> Set.of("alice").contains(userId) ? Optional.of(userId) : Optional.empty());

    @AfterEach void clear() {
        SecurityContextHolder.clearContext();
    }

    private <T> T proxy(Class<T> type, java.lang.reflect.InvocationHandler handler) {
        return type.cast(Proxy.newProxyInstance(getClass().getClassLoader(), new Class<?>[] {type}, handler));
    }

    private void run() throws Exception {
        HttpSession session = proxy(HttpSession.class, (p, method, args) -> {
            if (method.getName().equals("invalidate")) invalidated.set(true);
            return null;
        });
        HttpServletRequest request = proxy(HttpServletRequest.class, (p, method, args) ->
                method.getName().equals("getSession") ? session : null);
        HttpServletResponse response = proxy(HttpServletResponse.class, (p, method, args) -> {
            if (method.getName().equals("sendError")) error.set((Integer) args[0]);
            return null;
        });
        FilterChain chain = (req, res) -> passed.set(true);
        filter.doFilterInternal(request, response, chain);
    }

    private static void signIn(String userId) {
        SecurityContextHolder.getContext().setAuthentication(new UsernamePasswordAuthenticationToken(
                userId, null, List.of(new SimpleGrantedAuthority("ROLE_USER"))));
    }

    @Test void existingAccountsPassThrough() throws Exception {
        signIn("alice");
        run();
        assertTrue(passed.get());
        assertEquals(0, error.get());
        assertFalse(invalidated.get());
    }

    @Test void anonymousRequestsPassThrough() throws Exception {
        SecurityContextHolder.getContext().setAuthentication(new AnonymousAuthenticationToken(
                "key", "anonymousUser", List.of(new SimpleGrantedAuthority("ROLE_ANONYMOUS"))));
        run();
        assertTrue(passed.get());
        SecurityContextHolder.clearContext();
        passed.set(false);
        run();
        assertTrue(passed.get());
    }

    @Test void sessionsOfDeletedAccountsAreEnded() throws Exception {
        signIn("deleted-user");
        run();
        assertFalse(passed.get(), "handlers must not run for a deleted account");
        assertEquals(401, error.get());
        assertTrue(invalidated.get());
        assertNull(SecurityContextHolder.getContext().getAuthentication());
    }
}
