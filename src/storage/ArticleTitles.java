package storage;

import java.util.Locale;
import java.util.Set;

public final class ArticleTitles {
    private static final Set<String> SITE_PAGES = Set.of("accessibility statement", "legal notice", "data privacy policy", "privacy policy");
    public static boolean isSitePage(String title) {
        return title != null && SITE_PAGES.contains(title.strip().toLowerCase(Locale.ROOT));
    }
    private ArticleTitles() {}
}
