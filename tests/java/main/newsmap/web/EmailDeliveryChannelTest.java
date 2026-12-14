package main.newsmap.web;

import jakarta.mail.Address;
import jakarta.mail.MessagingException;
import jakarta.mail.SendFailedException;
import jakarta.mail.internet.InternetAddress;
import jakarta.mail.internet.MimeMessage;
import main.newsmap.web.DeliveryChannel.DeliveryMessage;
import main.newsmap.web.DeliveryChannel.Outcome;
import main.newsmap.web.dto.PersonalizationDTO.NotificationDTO;
import org.eclipse.angus.mail.smtp.SMTPAddressFailedException;
import org.eclipse.angus.mail.smtp.SMTPSendFailedException;
import org.junit.jupiter.api.Test;
import org.springframework.mail.MailAuthenticationException;
import org.springframework.mail.MailException;
import org.springframework.mail.MailSendException;
import org.springframework.mail.javamail.JavaMailSenderImpl;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;

class EmailDeliveryChannelTest {

    private static NotificationDTO notification(String id, String title, String reason, String at) {
        return new NotificationDTO(id, "alice", "event-1", "u-" + id, "CREATED", "NORMAL", title,
                "Flooding in Valencia", List.of(reason), at, at, null);
    }

    private static DeliveryMessage message(String priority, NotificationDTO... items) {
        return new DeliveryMessage("out_abc123", "out_abc123", "alice", "event-1", priority, 1, List.of(items));
    }

    static final String SECRET = "test-unsubscribe-secret-0123456789abcdef";
    private static final UnsubscribeTokens TOKENS = new UnsubscribeTokens(SECRET, "", "https://newsmap.example/");

    private static EmailDeliveryChannel channel(CapturingSender sender, Optional<String> email) {
        return new EmailDeliveryChannel(sender, userId -> email, true,
                "NewsMap <alerts@newsmap.example>", "https://newsmap.example/", "https://newsmap.example/settings", TOKENS);
    }

    @Test void sendsAPlainTextDigestWithStableHeaders() throws Exception {
        var sender = new CapturingSender();
        var result = channel(sender, Optional.of("alice@example.com")).deliver(message("HIGH",
                notification("n1", "New event on your Radar", "Followed location: Spain", "2026-12-07T10:00:00Z"),
                notification("n2", "A followed event has a new source", "Followed event", "2026-12-07T10:04:00Z")
        ));

        assertEquals(Outcome.SENT, result.outcome());
        assertFalse(result.detail().contains("alice@example.com"), "audit detail must not store the full address");
        MimeMessage sent = sender.sent.getFirst();
        assertEquals("alice@example.com", ((InternetAddress) sent.getAllRecipients()[0]).getAddress());
        assertEquals("alerts@newsmap.example", ((InternetAddress) sent.getFrom()[0]).getAddress());
        assertEquals("[Important] 2 updates: Flooding in Valencia", sent.getSubject());
        assertEquals("<out_abc123@newsmap.example>", sent.getHeader("Message-ID")[0]);
        assertEquals("out_abc123", sent.getHeader("X-NewsMap-Delivery-Id")[0]);
        String unsubscribeUrl = "https://newsmap.example/api/email/unsubscribe?u=alice&t=" + TOKENS.sign("alice");
        assertEquals("<" + unsubscribeUrl + ">", sent.getHeader("List-Unsubscribe")[0]);
        assertEquals("List-Unsubscribe=One-Click", sent.getHeader("List-Unsubscribe-Post")[0]);
        String body = (String) sent.getContent();
        assertTrue(body.contains("- New event on your Radar (2026-12-07T10:00:00Z)"));
        assertTrue(body.contains("- A followed event has a new source (2026-12-07T10:04:00Z)"));
        assertTrue(body.contains("Why you're getting this: Followed location: Spain; Followed event"));
        assertTrue(body.contains("Open NewsMap: https://newsmap.example\n"));
        assertTrue(body.contains("Change these emails: https://newsmap.example/settings\n"));
        assertTrue(body.contains("Unsubscribe: " + unsubscribeUrl + "\n"));
    }

    @Test void singleNotificationSubjectUsesItsTitle() {
        var channel = channel(new CapturingSender(), Optional.of("alice@example.com"));
        assertEquals("New event on your Radar: Flooding in Valencia", channel.subjectFor(message("NORMAL",
                notification("n1", "New event on your Radar", "Followed location: Spain", "2026-12-07T10:00:00Z"))));
    }

    @Test void skipsOrRetriesWhenItCannotSend() {
        var item = notification("n1", "New event on your Radar", "Followed location: Spain", "2026-12-07T10:00:00Z");
        assertEquals(Outcome.SKIPPED, channel(new CapturingSender(), Optional.empty())
                .deliver(message("NORMAL", item)).outcome());
        var disabled = new EmailDeliveryChannel(new CapturingSender(), id -> Optional.of("a@example.com"), false,
                "alerts@newsmap.example", "https://newsmap.example", "", TOKENS);
        assertEquals(Outcome.SKIPPED, disabled.deliver(message("NORMAL", item)).outcome());
        var noSender = new EmailDeliveryChannel(null, id -> Optional.of("a@example.com"), true,
                "alerts@newsmap.example", "https://newsmap.example", "", TOKENS);
        assertEquals(Outcome.RETRY, noSender.deliver(message("NORMAL", item)).outcome());
        var sender = new CapturingSender();
        var noSecret = new EmailDeliveryChannel(sender, id -> Optional.of("a@example.com"), true,
                "alerts@newsmap.example", "https://newsmap.example", "",
                new UnsubscribeTokens("", "", "https://newsmap.example"));
        var withoutSecret = noSecret.deliver(message("NORMAL", item));
        assertEquals(Outcome.RETRY, withoutSecret.outcome());
        assertTrue(withoutSecret.detail().contains("NEWSMAP_UNSUBSCRIBE_SECRET"));
        assertTrue(sender.sent.isEmpty(), "no email may leave without a working unsubscribe link");
    }

    @Test void classifiesSmtpFailures() throws Exception {
        var item = notification("n1", "New event on your Radar", "Followed location: Spain", "2026-12-07T10:00:00Z");
        InternetAddress rcpt = new InternetAddress("alice@example.com");

        var hardBounce = new SendFailedException("Invalid Addresses",
                new SMTPAddressFailedException(rcpt, "RCPT TO", 550, "550 5.1.1 User unknown"),
                new Address[0], new Address[0], new Address[] {rcpt});
        assertEquals(Outcome.PERMANENT_FAILURE, deliverFailing(item, sendFailure(hardBounce)));

        var greylisted = new SMTPSendFailedException("DATA", 451, "451 4.7.1 Try again later",
                null, new Address[0], new Address[] {rcpt}, new Address[0]);
        assertEquals(Outcome.RETRY, deliverFailing(item, sendFailure(greylisted)));

        var rejectedMessage = new SMTPSendFailedException("DATA", 554, "554 5.7.1 Message rejected",
                null, new Address[0], new Address[] {rcpt}, new Address[0]);
        assertEquals(Outcome.PERMANENT_FAILURE, deliverFailing(item, sendFailure(rejectedMessage)));

        var connectionRefused = new MailSendException("Mail server connection failed",
                new MessagingException("Could not connect to SMTP host"));
        assertEquals(Outcome.RETRY, deliverFailing(item, connectionRefused));

        assertEquals(Outcome.RETRY, deliverFailing(item, new MailAuthenticationException("535 bad credentials")));
    }

    @Test void malformedAddressIsPermanent() {
        var item = notification("n1", "New event on your Radar", "Followed location: Spain", "2026-12-07T10:00:00Z");
        var result = channel(new CapturingSender(), Optional.of("not an address@@"))
                .deliver(message("NORMAL", item));
        assertEquals(Outcome.PERMANENT_FAILURE, result.outcome());
    }

    private static MailSendException sendFailure(Exception cause) {
        return new MailSendException(Map.of(new Object(), cause));
    }

    private static Outcome deliverFailing(NotificationDTO item, MailException failure) {
        var sender = new CapturingSender();
        sender.failure = failure;
        return channel(sender, Optional.of("alice@example.com")).deliver(message("NORMAL", item)).outcome();
    }

    /** A real JavaMailSenderImpl (so messages are built exactly as in production) that never connects. */
    private static final class CapturingSender extends JavaMailSenderImpl {
        final List<MimeMessage> sent = new ArrayList<>();
        MailException failure;

        @Override
        public void send(MimeMessage... mimeMessages) {
            if (failure != null) throw failure;
            for (MimeMessage message : mimeMessages) {
                try {
                    String messageId = message.getMessageID();
                    message.saveChanges();
                    if (messageId != null) message.setHeader("Message-ID", messageId);
                } catch (MessagingException e) {
                    throw new IllegalStateException(e);
                }
                sent.add(message);
            }
        }

        @Override
        public void send(MimeMessage mimeMessage) {
            send(new MimeMessage[] {mimeMessage});
        }
    }
}
