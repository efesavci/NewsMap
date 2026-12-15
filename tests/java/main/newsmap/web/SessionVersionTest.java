package main.newsmap.web;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import java.nio.file.Path;
import java.sql.DriverManager;
import static org.junit.jupiter.api.Assertions.*;

class SessionVersionTest {
    @Test void migrateAndRevoke(@TempDir Path temp) throws Exception {
        Path db = temp.resolve("sessions.db");
        try (var connection = DriverManager.getConnection("jdbc:sqlite:" + db);
             var sql = connection.createStatement()) {
            sql.execute("CREATE TABLE users(user_id TEXT PRIMARY KEY, display_name TEXT, created_at TEXT)");
            sql.execute("CREATE TABLE accounts(user_id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, created_at TEXT, last_login_at TEXT)");
        }
        var store = new AccountStore(db);
        var encoder = new BCryptPasswordEncoder(4);
        String old = "sample-previous", next = "sample-replacement";
        var first = store.signup("one@example.org",old,"One",encoder);
        var other = store.signup("two@example.org",old,"Two",encoder);
        String id = first.userId();
        assertFalse(store.changePassword(id,"wrong",next,encoder));
        assertThrows(IllegalArgumentException.class, () -> store.changePassword(id,old,old,encoder));
        assertThrows(IllegalArgumentException.class, () -> store.changePassword(id,old,"é".repeat(37),encoder));
        assertEquals(0L,store.version(id).orElseThrow().longValue());
        assertTrue(store.changePassword(id,old,next,encoder));
        assertTrue(store.authenticate(first.email(),old,encoder).isEmpty());
        assertTrue(store.authenticate(first.email(),next,encoder).isPresent());
        assertEquals(1L,store.version(id).orElseThrow().longValue());
        store.signOutEverywhere(id);
        assertEquals(2L,new AccountStore(db).version(id).orElseThrow().longValue());
        assertEquals(0L,store.version(other.userId()).orElseThrow().longValue());
        assertTrue(store.version("missing").isEmpty());
    }
}
