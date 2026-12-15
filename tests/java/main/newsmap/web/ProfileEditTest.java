package main.newsmap.web;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

import java.nio.file.Path;
import java.sql.DriverManager;

import static org.junit.jupiter.api.Assertions.*;

class ProfileEditTest {
    @Test
    void renameOnlyCurrentAccount(@TempDir Path temp) throws Exception {
        Path db = temp.resolve("profile.db");
        try (var connection = DriverManager.getConnection("jdbc:sqlite:" + db);
             var statement = connection.createStatement()) {
            statement.execute("CREATE TABLE users(user_id TEXT PRIMARY KEY, display_name TEXT, created_at TEXT)");
        }
        var store = new AccountStore(db);
        var encoder = new BCryptPasswordEncoder(4);
        var auth = new AuthController(store, encoder);
        var first = store.signup("one@example.org", "example-password", "First", encoder);
        var other = store.signup("two@example.org", "example-password", "Other", encoder);
        var edit = new AuthController.ProfileEdit("  New name  ");
        assertEquals(401, assertThrows(ResponseStatusException.class,
                () -> auth.editProfile(null, edit)).getStatusCode().value());
        assertEquals(400, assertThrows(ResponseStatusException.class,
                () -> auth.editProfile(first::userId, new AuthController.ProfileEdit(" "))).getStatusCode().value());
        assertEquals("New name", auth.editProfile(first::userId, edit).displayName());
        assertEquals("New name", auth.me(first::userId).displayName());
        assertEquals(other, auth.me(other::userId));
        assertEquals(first.email(), auth.me(first::userId).email());
    }
}
