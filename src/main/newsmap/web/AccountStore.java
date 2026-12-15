package main.newsmap.web;

import main.newsmap.web.dto.AuthDTO.AccountDTO;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;
import java.util.regex.Pattern;

@Component
public class AccountStore {
    private static final Path DEFAULT_DATABASE = Path.of("data/personalization.db");
    private final Path database;
    private static final Pattern EMAIL = Pattern.compile("^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$");

    public AccountStore() {
        this(DEFAULT_DATABASE);
    }

    AccountStore(Path database) {
        this.database = database.toAbsolutePath();
        try {
            Files.createDirectories(this.database.getParent());
            try (Connection connection = open()) {
                connection.createStatement().executeUpdate("PRAGMA foreign_keys = ON");
                connection.createStatement().executeUpdate("""
                        CREATE TABLE IF NOT EXISTS accounts (
                            user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                            password_hash TEXT NOT NULL,
                            created_at TEXT NOT NULL,
                            last_login_at TEXT,
                            session_version INTEGER NOT NULL DEFAULT 0
                        )
                        """);
                try (var schema = connection.createStatement()) {
                    boolean present = false;
                    try (var columns = schema.executeQuery("PRAGMA table_info(accounts)")) {
                        while (columns.next()) present |= "session_version".equals(columns.getString("name"));
                    }
                    if (!present) schema.executeUpdate(
                            "ALTER TABLE accounts ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0");
                }
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not initialize account storage", e);
        }
    }

    public synchronized AccountDTO signup(
            String rawEmail,
            String rawPassword,
            String rawDisplayName,
            PasswordEncoder encoder
    ) {
        String email = normalizeEmail(rawEmail);
        String password = validatePassword(rawPassword);
        String displayName = normalizeDisplayName(rawDisplayName);
        String userId = "usr_" + UUID.randomUUID().toString().replace("-", "");
        String now = Instant.now().toString();

        try (Connection connection = open()) {
            connection.createStatement().executeUpdate("PRAGMA foreign_keys = ON");
            connection.setAutoCommit(false);
            try (PreparedStatement profile = connection.prepareStatement("""
                         INSERT INTO users (user_id, display_name, created_at) VALUES (?, ?, ?)
                         """);
                 PreparedStatement account = connection.prepareStatement("""
                         INSERT INTO accounts (user_id, email, password_hash, created_at, last_login_at)
                         VALUES (?, ?, ?, ?, ?)
                         """)) {
                profile.setString(1, userId);
                profile.setString(2, displayName);
                profile.setString(3, now);
                profile.executeUpdate();

                account.setString(1, userId);
                account.setString(2, email);
                account.setString(3, encoder.encode(password));
                account.setString(4, now);
                account.setString(5, now);
                account.executeUpdate();
                connection.commit();
                return new AccountDTO(userId, email, displayName, now);
            } catch (Exception e) {
                connection.rollback();
                if (e instanceof SQLException sql && sql.getMessage().toLowerCase(Locale.ROOT).contains("unique")) {
                    throw new IllegalArgumentException("An account with this email already exists");
                }
                throw e;
            }
        } catch (IllegalArgumentException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("Could not create account", e);
        }
    }

    public synchronized Optional<AccountDTO> authenticate(
            String rawEmail,
            String rawPassword,
            PasswordEncoder encoder
    ) {
        String email;
        try {
            email = normalizeEmail(rawEmail);
        } catch (IllegalArgumentException ignored) {
            return Optional.empty();
        }
        if (rawPassword == null) return Optional.empty();
        try (Connection connection = open();
             PreparedStatement statement = connection.prepareStatement("""
                     SELECT a.user_id, a.email, a.password_hash, a.created_at, u.display_name
                     FROM accounts a JOIN users u ON u.user_id = a.user_id
                     WHERE a.email = ?
                     """)) {
            statement.setString(1, email);
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next() || !encoder.matches(rawPassword, result.getString("password_hash"))) {
                    return Optional.empty();
                }
                AccountDTO account = fromResult(result);
                try (PreparedStatement update = connection.prepareStatement(
                        "UPDATE accounts SET last_login_at = ? WHERE user_id = ?")) {
                    update.setString(1, Instant.now().toString());
                    update.setString(2, account.userId());
                    update.executeUpdate();
                }
                return Optional.of(account);
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not authenticate account", e);
        }
    }

    static final String VERSION = "newsmap.sessionVersion";

    synchronized Optional<Long> version(String userId) {
        try (var connection = open();
             var query = connection.prepareStatement("SELECT session_version FROM accounts WHERE user_id = ?")) {
            query.setString(1, userId);
            try (var row = query.executeQuery()) {
                return row.next() ? Optional.of(row.getLong(1)) : Optional.empty();
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not check session", e);
        }
    }

    synchronized void signOutEverywhere(String userId) {
        try (var connection = open();
             var update = connection.prepareStatement(
                     "UPDATE accounts SET session_version = session_version + 1 WHERE user_id = ?")) {
            update.setString(1, userId);
            update.executeUpdate();
        } catch (Exception e) {
            throw new IllegalStateException("Could not end sessions", e);
        }
    }

    synchronized boolean changePassword(String userId, String current, String replacement, PasswordEncoder encoder) {
        validatePassword(replacement);
        if (replacement.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 72 || replacement.equals(current))
            throw new IllegalArgumentException("Choose a different password within 72 bytes");
        if (current == null || current.length() > 128) return false;
        try (var connection = open();
             var query = connection.prepareStatement("SELECT password_hash FROM accounts WHERE user_id = ?");
             var update = connection.prepareStatement("""
                     UPDATE accounts SET password_hash = ?, session_version = session_version + 1
                     WHERE user_id = ? AND password_hash = ?
                     """)) {
            query.setString(1, userId);
            String hash;
            try (var row = query.executeQuery()) {
                if (!row.next()) return false;
                hash = row.getString(1);
            }
            if (!encoder.matches(current, hash)) return false;
            update.setString(1, encoder.encode(replacement));
            update.setString(2, userId);
            update.setString(3, hash);
            return update.executeUpdate() == 1;
        } catch (Exception e) {
            throw new IllegalStateException("Could not change password", e);
        }
    }

    public synchronized Optional<AccountDTO> rename(String userId, String name) {
        String displayName = normalizeDisplayName(name);
        try (Connection connection = open();
             PreparedStatement statement = connection.prepareStatement(
                     "UPDATE users SET display_name = ? WHERE user_id = ? AND user_id IN (SELECT user_id FROM accounts)")) {
            statement.setString(1, displayName);
            statement.setString(2, userId);
            if (statement.executeUpdate() == 0) return Optional.empty();
        } catch (Exception e) {
            throw new IllegalStateException("Could not update display name", e);
        }
        return findByUserId(userId);
    }

    public synchronized Optional<AccountDTO> findByUserId(String userId) {
        try (Connection connection = open();
             PreparedStatement statement = connection.prepareStatement("""
                     SELECT a.user_id, a.email, a.created_at, u.display_name
                     FROM accounts a JOIN users u ON u.user_id = a.user_id
                     WHERE a.user_id = ?
                     """)) {
            statement.setString(1, userId);
            try (ResultSet result = statement.executeQuery()) {
                return result.next() ? Optional.of(fromResult(result)) : Optional.empty();
            }
        } catch (Exception e) {
            throw new IllegalStateException("Could not read account", e);
        }
    }

    private AccountDTO fromResult(ResultSet result) throws SQLException {
        return new AccountDTO(
                result.getString("user_id"),
                result.getString("email"),
                result.getString("display_name"),
                result.getString("created_at")
        );
    }

    private Connection open() throws Exception {
        return DriverManager.getConnection("jdbc:sqlite:" + database);
    }

    private String normalizeEmail(String rawEmail) {
        String email = rawEmail == null ? "" : rawEmail.trim().toLowerCase(Locale.ROOT);
        if (email.length() > 254 || !EMAIL.matcher(email).matches()) {
            throw new IllegalArgumentException("Enter a valid email address");
        }
        return email;
    }

    private String validatePassword(String password) {
        if (password == null || password.length() < 10 || password.length() > 128) {
            throw new IllegalArgumentException("Password must be between 10 and 128 characters");
        }
        return password;
    }

    private String normalizeDisplayName(String rawDisplayName) {
        String displayName = rawDisplayName == null ? "" : rawDisplayName.trim();
        if (displayName.length() < 2 || displayName.length() > 60) {
            throw new IllegalArgumentException("Display name must be between 2 and 60 characters");
        }
        return displayName;
    }
}
