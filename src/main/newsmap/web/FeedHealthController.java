package main.newsmap.web;

import java.time.Duration;
import java.time.Instant;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class FeedHealthController {
    private final PipelineRunStore runs;

    public FeedHealthController(PipelineRunStore runs) {
        this.runs = runs;
    }

    public record FeedHealth(String state, String lastCheck, long ageMinutes) {}

    static FeedHealth describe(Instant last, Instant now) {
        if (last == null) return new FeedHealth("WAITING", null, -1);
        long age = Math.max(0, Duration.between(last, now).toMinutes());
        return new FeedHealth(age >= 65 ? "OVERDUE" : age >= 45 ? "STALE" : "OK",
                last.toString(), age);
    }

    @GetMapping("/api/health/feed")
    public ResponseEntity<FeedHealth> feed() {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
                .body(describe(runs.lastSuccessfulCheck(), Instant.now()));
    }
}
