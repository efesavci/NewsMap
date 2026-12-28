package feeds;

import java.net.URI;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class PublisherFeedTest {
    private static final URI FEED = URI.create("https://news.example/world/rss");

    @Test void rssPreservesOrderAndDeduplicatesWithinBudget() {
        var rss = "<rss><channel><link>/home</link>" +
            "<item><link>/one#x</link></item><item><link>/one</link></item>" +
            "<item><link><![CDATA[/two?a=1&b=2]]></link></item><item><link>/three</link></item></channel></rss>";
        assertEquals(List.of("https://news.example/one", "https://news.example/two?a=1&b=2"),
            PublisherFeed.links(rss, FEED, "news.example", 2));
    }

    @Test void atomRejectsNonArticlesAndForeignOrigins() {
        var atom = """
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry><link rel="self" href="/api"/><link rel="alternate" href="story"/></entry>
              <entry><link href="//news.example.evil/story"/></entry>
              <entry><link href="https://other@news.example/path"/></entry>
              <entry><link href="http://news.example/insecure"/></entry>
              <entry><link href="https://news.example:8888/x"/></entry>
              <entry><link href="bad url"/></entry><entry><link href="/last"/></entry>
            </feed>""";
        assertEquals(List.of("https://news.example/world/story", "https://news.example/last"),
            PublisherFeed.links(atom, FEED, "news.example", 10));
    }
}
