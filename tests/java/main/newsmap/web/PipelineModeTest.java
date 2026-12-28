package main.newsmap.web;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;

class PipelineModeTest {
    @Test void feedsAreTheDefault() throws Exception {
        assertTrue(Files.readAllLines(Path.of("resources/application.properties"))
                .contains("newsmap.pipeline.mode=${NEWSMAP_PIPELINE_MODE:rss}"));
        assertTrue(Files.readString(Path.of("run_pipeline.sh")).contains("-Dexec.mainClass=\"feeds.FeedIngest\""));
    }

    @Test void anUnknownModeStopsInsteadOfCrawling() {
        assertThrows(IllegalArgumentException.class, () -> PipelineScheduler.collect("RSS ", 1));
    }
}
