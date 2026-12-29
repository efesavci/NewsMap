package feeds;

import java.net.URI;
import java.time.Instant;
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

    @Test void rssKeepsTheFullestTextAsPlainText() {
        var entries = PublisherFeed.entries("""
            <rss xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>
              <item><title>Floods &amp;amp; landslides</title><link>https://news.example/a</link>
                <description>&lt;p&gt;Short.&lt;/p&gt;</description>
                <content:encoded><![CDATA[<p>Rivers rose.</p><p>Roads closed.</p><script>x()</script> <a href="/a">Continue reading...</a>]]></content:encoded>
                <pubDate>Sun, 27 Dec 2026 22:17:24 +0100</pubDate></item>
              <item><title>Second</title><link>https://news.example/b</link><description>Plain summary</description>
                <dc:date>2026-12-27T10:00:00Z</dc:date></item>
              <item><title>Third</title><link>https://news.example/c</link></item>
            </channel></rss>""", FEED, "news.example", 10);
        assertEquals(new PublisherFeed.Entry("https://news.example/a", "Floods & landslides", "Rivers rose. Roads closed.",
            Instant.parse("2026-12-27T21:17:24Z")), entries.get(0));
        assertEquals("Plain summary", entries.get(1).text());
        assertEquals(Instant.parse("2026-12-27T10:00:00Z"), entries.get(1).publishedAt());
        assertEquals(new PublisherFeed.Entry("https://news.example/c", "Third", "", null), entries.get(2));
    }

    @Test void atomReadsSummaryContentAndPublicationTime() {
        var entries = PublisherFeed.entries("""
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry><title type="html">A &lt;b&gt;big&lt;/b&gt; vote</title><link href="/a"/>
                <summary>Turnout &lt; 50%</summary>
                <updated>2026-12-28T00:00:00Z</updated><published>2026-12-27T08:30:00+02:00</published></entry>
              <entry><title>XHTML</title><link href="/b"/><summary>Short</summary>
                <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml"><p>First part.</p><p>Second part.</p></div></content>
                <updated>2026-12-26T00:00:00Z</updated></entry>
              <entry><title>HTML</title><link href="/c"/><content type="html">&lt;p&gt;Body&lt;/p&gt;</content></entry>
            </feed>""", FEED, "news.example", 10);
        assertEquals(new PublisherFeed.Entry("https://news.example/a", "A big vote", "Turnout < 50%",
            Instant.parse("2026-12-27T06:30:00Z")), entries.get(0));
        assertEquals("First part. Second part.", entries.get(1).text());
        assertEquals(Instant.parse("2026-12-26T00:00:00Z"), entries.get(1).publishedAt());
        assertEquals("Body", entries.get(2).text());
    }

    @Test void readsTheTimesFeedsUse() {
        var expected = Instant.parse("2026-12-27T21:17:00Z");
        for (String raw : List.of("Sun, 27 Dec 2026 21:17:00 GMT", "Mon, 27 Dec 2026 21:17:00 GMT", "27 Dec 2026 21:17 UT", "Sun, 27 Dec 26 21:17:00 +0000", "Sun, 27 Dec 2026 21:17:00 GMT+0000",
                "Sun, 27 Dec 2026 16:17:00 EST", "Sun, 27 Dec 2026 22:17:00 +01:00", "2026-12-27T22:17:00+01:00", "2026-12-27T21:17:00")) {
            assertEquals(expected, PublisherFeed.time(raw), raw);
        }
        assertEquals(Instant.parse("2026-12-27T00:00:00Z"), PublisherFeed.time("2026-12-27"));
        assertEquals(Instant.parse("2026-12-02T00:00:00Z"), PublisherFeed.time("Dec 2, 2026"));
        assertNull(PublisherFeed.time("Feb 30, 2026"));
        assertNull(PublisherFeed.time("yesterday"));
        assertNull(PublisherFeed.time("31 Foo 2026 10:00 GMT"));
    }

    @Test void bylinesKeepNamesAndDropAddresses() {
        String rss = "<rss><channel><item><title>A</title><link>https://news.example/a</link>%s</item></channel></rss>";
        for (var pair : java.util.Map.of("<dc:creator><![CDATA[Ana Ruiz]]></dc:creator><dc:creator>Bo Li</dc:creator>", "Ana Ruiz, Bo Li",
                "<author>desk@news.example (Ana Ruiz)</author>", "Ana Ruiz", "<author>desk@news.example</author>", "", "", "",
                "<dc:creator><![CDATA[Ana Ruiz <a.ruiz@news.example>]]></dc:creator>", "Ana Ruiz",
                "<dc:creator>Ana Ruiz, mailto:a@news.example, https://news.example/ana</dc:creator>", "Ana Ruiz",
                "<dc:creator>ana [at] news.example</dc:creator>", "",
                "<dc:creator>eng editor 1</dc:creator>", "", "<dc:creator>Guest Contributor</dc:creator>", "").entrySet()) {
            assertEquals(pair.getValue(), PublisherFeed.entries(rss.formatted(pair.getKey()), FEED, "news.example", 1).get(0).byline(), pair.getKey());
        }
        String atom = "<feed><entry><title>A</title><link href=\"https://news.example/a\"/><author><name>Ana Ruiz</name><email>a@news.example</email></author></entry></feed>";
        assertEquals("Ana Ruiz", PublisherFeed.entries(atom, FEED, "news.example", 1).get(0).byline());
    }

    @Test void rssOneFeedsAreRead() {
        String rdf = """
            <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">
              <channel><title>Feed</title></channel>
              <item><title>One</title><link>https://news.example/a</link><description>Text</description></item>
            </rdf:RDF>""";
        assertTrue(PublisherFeed.isFeed(rdf));
        assertEquals(List.of("https://news.example/a"), PublisherFeed.links(rdf, FEED, "news.example", 10));
    }
}
