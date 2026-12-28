package crawler;

import java.util.regex.Pattern;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.jsoup.select.Elements;
import storage.Article;
import storage.ArticleTitles;
import storage.SiteConfig;

/** Reads an article's title and text, and says why a page is not usable as one. */
final class ArticleExtractor {
    private ArticleExtractor() {}

    static String title(Document doc, SiteConfig config) {
        Element headline = doc.selectFirst(config.articleTitle());
        return headline == null ? "" : headline.text();
    }

    static String body(Document doc, SiteConfig config) {
        Elements paragraphs = doc.select(config.articleBody());
        for (String ignored : config.ignoredParagraphs()) {
            Pattern pattern = Pattern.compile(ignored);
            paragraphs.removeIf(p -> pattern.matcher(p.text()).find());
        }
        return paragraphs.text();
    }

    /** A stable reason for the run's diagnostics, or null when the article can be kept. */
    static String problem(Article article) {
        if (ArticleTitles.isSitePage(article.title())) return "site_page";
        if (article.body() == null || article.body().isBlank()) return "empty_body";
        return null;
    }
}
