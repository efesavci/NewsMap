package main.newsmap.web;

import org.junit.jupiter.api.Test;
import org.springframework.boot.autoconfigure.http.HttpMessageConvertersAutoConfiguration;
import org.springframework.boot.autoconfigure.ImportAutoConfiguration;
import org.springframework.boot.autoconfigure.jackson.JacksonAutoConfiguration;
import org.springframework.boot.autoconfigure.web.servlet.DispatcherServletAutoConfiguration;
import org.springframework.boot.autoconfigure.web.servlet.ServletWebServerFactoryAutoConfiguration;
import org.springframework.boot.autoconfigure.web.servlet.WebMvcAutoConfiguration;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.context.ServletWebServerApplicationContext;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Import;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** Runs the filter in a real server on a free local port, with compression on as in application.properties. */
class EventFeedCachingTest {
    private static volatile String title;

    @Configuration
    @ImportAutoConfiguration({ServletWebServerFactoryAutoConfiguration.class, DispatcherServletAutoConfiguration.class,
            WebMvcAutoConfiguration.class, JacksonAutoConfiguration.class, HttpMessageConvertersAutoConfiguration.class})
    @Import({EventFeedCaching.class, Pages.class})
    static class App {}

    @RestController
    static class Pages {
        @GetMapping({"/api/events", "/api/notifications"})
        Map<String, String> page() { return Map.of("title", title); }
    }

    @Test
    void unchangedListCostsNoBodyAndAChangeIsSeenAtOnce() throws Exception {
        title = "made-up story ".repeat(500);
        var builder = new SpringApplicationBuilder(App.class)
                .properties("server.port=0", "server.address=127.0.0.1", "server.compression.enabled=true", "spring.main.banner-mode=off");
        try (var context = (ServletWebServerApplicationContext) builder.run()) {
            String base = "http://127.0.0.1:" + context.getWebServer().getPort();

            HttpResponse<byte[]> first = get(base + "/api/events?status=ACTIVE", null);
            String etag = first.headers().firstValue("ETag").orElseThrow();
            assertEquals(200, first.statusCode());
            assertEquals("private, no-cache", first.headers().firstValue("Cache-Control").orElseThrow());
            assertEquals("gzip", first.headers().firstValue("Content-Encoding").orElseThrow());

            HttpResponse<byte[]> same = get(base + "/api/events?status=ACTIVE", etag);
            assertEquals(304, same.statusCode());
            assertEquals(0, same.body().length);

            title = "another made-up story";
            HttpResponse<byte[]> changed = get(base + "/api/events?status=ACTIVE", etag);
            assertEquals(200, changed.statusCode());
            assertTrue(new String(changed.body()).contains("another made-up story"));

            HttpResponse<byte[]> account = get(base + "/api/notifications", null);
            assertTrue(account.headers().firstValue("ETag").isEmpty());
            assertTrue(account.headers().firstValue("Cache-Control").isEmpty());
        }
    }

    private static HttpResponse<byte[]> get(String url, String etag) throws Exception {
        var request = HttpRequest.newBuilder(URI.create(url)).header("Accept-Encoding", "gzip");
        if (etag != null) request.header("If-None-Match", etag);
        return HttpClient.newHttpClient().send(request.build(), HttpResponse.BodyHandlers.ofByteArray());
    }
}
