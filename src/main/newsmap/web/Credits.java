package main.newsmap.web;

import feeds.FeedSource;
import java.io.IOException;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import main.newsmap.web.dto.EventFeedDTO.EventArticleDTO;
import main.newsmap.web.dto.EventFeedDTO.EventDTO;

/** Adds the licence a report needs next to it, and hides its text when the author it must be credited to is unknown. */
final class Credits {
    private static volatile Map<String, FeedSource.Licence> licences;

    private Credits() {}

    static EventDTO apply(EventDTO event) {
        return apply(event, licences());
    }

    static EventDTO apply(EventDTO event, Map<String, FeedSource.Licence> licences) {
        List<EventArticleDTO> articles = event.articles();
        if (articles == null || articles.stream().noneMatch(article -> licence(article, licences) != null)) return event;
        Set<String> uncredited = new HashSet<>();
        List<EventArticleDTO> credited = articles.stream().map(article -> {
            FeedSource.Licence licence = licence(article, licences);
            if (licence == null) return article;
            boolean known = article.author() != null && !article.author().isBlank();
            if (!known) uncredited.add(article.articleId());
            return new EventArticleDTO(article.articleId(), article.title(), article.source(), article.url(),
                    article.publishTime(), article.matchScore(), article.matchSignals(), known ? article.excerpt() : "",
                    known ? article.author() : "", licence.name(), licence.url());
        }).toList();
        List<Map<String, String>> evidence = event.locationEvidence() == null ? null : event.locationEvidence().stream()
                .filter(quote -> !uncredited.contains(quote.get("articleId"))).toList();
        return new EventDTO(event.id(), event.title(), event.status(), event.createdAt(), event.updatedAt(),
                event.firstPublishedAt(), event.lastPublishedAt(), event.articleCount(), event.confidence(), event.lat(),
                event.lon(), event.location(), event.locationConfidence(), event.locationMethod(), event.category(),
                event.sources(), event.entities(), event.updates(), credited, event.tags(), event.locationScope(), evidence);
    }

    private static FeedSource.Licence licence(EventArticleDTO article, Map<String, FeedSource.Licence> licences) {
        return article.source() == null ? null : licences.get(FeedSource.site(article.source()));
    }

    private static Map<String, FeedSource.Licence> licences() {
        if (licences == null) {
            try {
                licences = FeedSource.licences();
            } catch (IOException e) {
                throw new IllegalStateException("Could not read publisher licences", e);
            }
        }
        return licences;
    }
}
