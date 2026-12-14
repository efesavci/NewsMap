package main.newsmap.web;

import jakarta.mail.MessagingException;
import jakarta.mail.SendFailedException;
import jakarta.mail.internet.AddressException;
import jakarta.mail.internet.InternetAddress;
import jakarta.mail.internet.MimeMessage;
import main.newsmap.web.dto.AuthDTO.AccountDTO;
import main.newsmap.web.dto.PersonalizationDTO.NotificationDTO;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.mail.MailAuthenticationException;
import org.springframework.mail.MailException;
import org.springframework.mail.MailParseException;
import org.springframework.mail.MailPreparationException;
import org.springframework.mail.MailSendException;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.MimeMessageHelper;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.function.Function;

/**
 * Sends one outbox bundle as a plain-text email digest over SMTP (Spring's JavaMailSender,
 * configured through the standard spring.mail.* properties).
 *
 * Failure classification: rejected or malformed addresses and permanent (5xx) SMTP replies are
 * PERMANENT_FAILURE, which the worker records as FAILED without retrying; everything else (timeouts,
 * connection errors, 4xx replies, authentication problems) is RETRY. Users without an account email
 * are SKIPPED.
 */
@Component
public class EmailDeliveryChannel implements DeliveryChannel {
    private final JavaMailSender mailSender;
    private final Function<String, Optional<String>> emailLookup;
    private final boolean enabled;
    private final String from;
    private final String appUrl;
    private final String preferencesUrl;
    private final String messageIdDomain;
    private final UnsubscribeTokens unsubscribe;

    @Autowired
    public EmailDeliveryChannel(
            ObjectProvider<JavaMailSender> mailSender,
            AccountStore accounts,
            UnsubscribeTokens unsubscribe,
            @Value("${newsmap.delivery.email.enabled:false}") boolean enabled,
            @Value("${newsmap.delivery.email.from:NewsMap <alerts@localhost>}") String from,
            @Value("${newsmap.delivery.email.app-url:http://localhost:5173}") String appUrl,
            @Value("${newsmap.delivery.email.preferences-url:}") String preferencesUrl
    ) {
        this(mailSender.getIfAvailable(), userId -> accounts.findByUserId(userId).map(AccountDTO::email),
                enabled, from, appUrl, preferencesUrl, unsubscribe);
    }

    EmailDeliveryChannel(
            JavaMailSender mailSender,
            Function<String, Optional<String>> emailLookup,
            boolean enabled,
            String from,
            String appUrl,
            String preferencesUrl,
            UnsubscribeTokens unsubscribe
    ) {
        this.unsubscribe = unsubscribe;
        this.mailSender = mailSender;
        this.emailLookup = emailLookup;
        this.enabled = enabled;
        this.from = from;
        this.appUrl = stripTrailingSlash(appUrl);
        this.preferencesUrl = preferencesUrl == null || preferencesUrl.isBlank()
                ? this.appUrl : preferencesUrl.trim();
        this.messageIdDomain = domainOf(from);
    }

    @Override
    public String name() {
        return "EMAIL";
    }

    @Override
    public DeliveryResult deliver(DeliveryMessage message) {
        if (!enabled) return DeliveryResult.skipped("Email delivery is disabled");
        if (mailSender == null) return DeliveryResult.retry("No mail sender configured (set spring.mail.host)");
        if (unsubscribe == null || !unsubscribe.configured()) {
            return DeliveryResult.retry("No unsubscribe secret configured (set NEWSMAP_UNSUBSCRIBE_SECRET)");
        }

        Optional<String> address = emailLookup.apply(message.userId());
        if (address.isEmpty() || address.get().isBlank()) {
            return DeliveryResult.skipped("No email address on file");
        }

        MimeMessage mime;
        try {
            mime = mailSender.createMimeMessage();
            MimeMessageHelper helper = new MimeMessageHelper(mime, false, StandardCharsets.UTF_8.name());
            helper.setFrom(from);
            helper.setTo(address.get());
            helper.setSubject(subjectFor(message));
            String unsubscribeUrl = unsubscribe.urlFor(message.userId());
            helper.setText(bodyFor(message, unsubscribeUrl), false);
            // Stable across retries so a resend after a crash can be de-duplicated downstream.
            mime.setHeader("X-NewsMap-Delivery-Id", message.idempotencyKey());
            // RFC 8058 one-click unsubscribe: mail clients POST List-Unsubscribe=One-Click to the signed URL.
            mime.setHeader("List-Unsubscribe", "<" + unsubscribeUrl + ">");
            mime.setHeader("List-Unsubscribe-Post", "List-Unsubscribe=One-Click");
            mime.setHeader("Auto-Submitted", "auto-generated");
            if ("HIGH".equals(message.priority())) mime.setHeader("Importance", "high");
            mime.saveChanges();
            // saveChanges() assigns a random Message-ID, so set ours afterwards.
            mime.setHeader("Message-ID", "<" + message.idempotencyKey() + "@" + messageIdDomain + ">");
        } catch (AddressException e) {
            return DeliveryResult.permanentFailure("Invalid address: " + e.getMessage());
        } catch (MessagingException | MailException e) {
            return DeliveryResult.permanentFailure("Could not build message: " + e.getMessage());
        }

        try {
            mailSender.send(mime);
            return DeliveryResult.sent("Accepted by SMTP server for " + mask(address.get()));
        } catch (MailParseException | MailPreparationException e) {
            return DeliveryResult.permanentFailure("Message rejected before sending: " + e.getMessage());
        } catch (MailAuthenticationException e) {
            return DeliveryResult.retry("SMTP authentication failed: " + e.getMessage());
        } catch (MailSendException e) {
            return isPermanent(e)
                    ? DeliveryResult.permanentFailure("Rejected by SMTP server: " + rootMessage(e))
                    : DeliveryResult.retry("SMTP send failed: " + rootMessage(e));
        } catch (MailException e) {
            return DeliveryResult.retry("Mail error: " + rootMessage(e));
        }
    }

    String subjectFor(DeliveryMessage message) {
        List<NotificationDTO> items = message.notifications();
        NotificationDTO latest = items.getLast();
        String prefix = "HIGH".equals(message.priority()) ? "[Important] " : "";
        if (items.size() == 1) return prefix + latest.title() + ": " + latest.body();
        return prefix + items.size() + " updates: " + latest.body();
    }

    String bodyFor(DeliveryMessage message, String unsubscribeUrl) {
        List<NotificationDTO> items = message.notifications();
        StringBuilder body = new StringBuilder();
        body.append(items.getLast().body()).append("\n\n");
        Set<String> reasons = new LinkedHashSet<>();
        for (NotificationDTO item : items) {
            body.append("- ").append(item.title()).append(" (").append(item.eventUpdatedAt()).append(")\n");
            reasons.addAll(item.reasons());
        }
        if (!reasons.isEmpty()) {
            body.append("\nWhy you're getting this: ").append(String.join("; ", reasons)).append('\n');
        }
        body.append("\nOpen NewsMap: ").append(appUrl).append('\n');
        body.append("Change these emails: ").append(preferencesUrl).append('\n');
        body.append("Unsubscribe: ").append(unsubscribeUrl).append('\n');
        return body.toString();
    }

    /** SMTP 5xx replies and addresses the server refused are permanent; 4xx and I/O are not. */
    static boolean isPermanent(MailSendException e) {
        for (Exception failure : e.getFailedMessages().values()) {
            if (isPermanentCause(failure)) return true;
        }
        for (Exception failure : e.getMessageExceptions()) {
            if (isPermanentCause(failure)) return true;
        }
        return isPermanentCause(e.getCause());
    }

    private static boolean isPermanentCause(Throwable error) {
        for (Throwable cause = error; cause != null; cause = cause.getCause()) {
            if (cause instanceof AddressException) return true;
            Integer code = smtpReturnCode(cause);
            if (code != null) return code >= 500 && code < 600;
            if (cause instanceof SendFailedException sendFailed) {
                var invalid = sendFailed.getInvalidAddresses();
                if (invalid != null && invalid.length > 0) return true;
            }
        }
        return false;
    }

    /** Reads getReturnCode() from Angus/JavaMail SMTP exceptions without a compile-time dependency. */
    private static Integer smtpReturnCode(Throwable error) {
        try {
            var method = error.getClass().getMethod("getReturnCode");
            Object value = method.invoke(error);
            return value instanceof Integer code && code > 0 ? code : null;
        } catch (ReflectiveOperationException ignored) {
            return null;
        }
    }

    private static String rootMessage(Throwable error) {
        Throwable root = error;
        while (root.getCause() != null && root.getCause() != root) root = root.getCause();
        String message = root.getMessage();
        return message == null ? root.getClass().getSimpleName() : message;
    }

    private static String mask(String email) {
        int at = email.indexOf('@');
        if (at <= 1) return "***" + (at >= 0 ? email.substring(at) : "");
        return email.charAt(0) + "***" + email.substring(at);
    }

    private static String stripTrailingSlash(String url) {
        String value = url == null ? "" : url.trim();
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        return value;
    }

    private static String domainOf(String from) {
        try {
            String address = new InternetAddress(from).getAddress();
            int at = address.indexOf('@');
            if (at >= 0 && at < address.length() - 1) return address.substring(at + 1);
        } catch (AddressException ignored) {
            // Fall through to the default.
        }
        return "newsmap.local";
    }
}
