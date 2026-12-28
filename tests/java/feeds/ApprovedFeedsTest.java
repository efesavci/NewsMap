package feeds;

import java.io.IOException;
import java.net.URI;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ApprovedFeedsTest {
    @Test void regionalFeedsKeepPublisherCreditAndOriginalLinks() throws IOException {
        var endpoints = Map.of("en.mercopress.com", "https://en.mercopress.com/rss/",
                "www.sanews.gov.za", "https://www.sanews.gov.za/south-africa-news-stories.xml");
        var sources = FeedSource.load(FeedSource.FOLDER, FeedSource.PAUSED_FOLDERS);
        for (var endpoint : endpoints.entrySet()) {
            var host = endpoint.getKey();
            var matches = sources.stream().filter(s -> host.equals(s.host())).toList();
            assertEquals(1, matches.size(), host);
            var source = matches.get(0);
            assertEquals(List.of(endpoint.getValue()), source.feeds());
            String url = "https://" + host + "/2026/12/28/example-story";
            String rss = "<rss><channel><item><title>Report</title><link>" + url +
                    "</link></item><item><link>https://unrelated.example/story</link></item></channel></rss>";
            var entries = PublisherFeed.entries(rss, URI.create(endpoint.getValue()), source.host(), 10);
            assertEquals(1, entries.size());
            assertEquals(url, source.articleUrl(entries.get(0).url()));
        }
    }
}
