package analysis;

import main.newsmap.model.HotspotCategory;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/** Headline-based fallback shared by the event feed and the legacy hotspot view. */
final class ClusterTopics {
    private record Rule(HotspotCategory category, Pattern terms) {
        Rule(HotspotCategory category, String terms) {
            this(category, Pattern.compile("\\b(?:" + terms + ")\\b"));
        }
    }

    // A tie favors the reported incident over its setting (e.g. theft at a hospital).
    private static final List<Rule> RULES = List.of(
        new Rule(HotspotCategory.WAR, "wars?|missiles?|airstrikes?|ceasefires?|troops|invasion|armed conflict|military offensive"),
        new Rule(HotspotCategory.CRIME, "theft|burglary|robbery|fraud|murders?|arrest(?:s|ed)?|kidnapp(?:ed|ing)|police"),
        new Rule(HotspotCategory.ENVIRONMENT, "climate|wildfires?|flood(?:s|ing)?|earthquakes?|hurricanes?|drought|emissions|pollution|conservation"),
        new Rule(HotspotCategory.SPORTS, "tennis|atp|wta|soccer|football|basketball|cricket|olympics|grand slam|world cup"),
        new Rule(HotspotCategory.TECHNOLOGY, "ai|artificial intelligence|tech|technology|software|cyberattack|chips?|semiconductors?|robots?|satellites?|nasa|spacex"),
        new Rule(HotspotCategory.HEALTH, "health|hospitals?|vaccines?|diseases?|outbreaks?|medical|cancer|patients?|virus"),
        new Rule(HotspotCategory.BUSINESS, "business|markets?|economy|economic|trade|tariffs?|banks?|stocks?|inflation|oil|finance|debt"),
        new Rule(HotspotCategory.POLITICS, "elections?|parliament|president|minister|congress|senate|government|legislation|treaty|diplomacy|sanctions?")
    );

    static HotspotCategory classify(List<String> headlines) {
        String text = String.join("\n", headlines.stream().filter(java.util.Objects::nonNull)
            .map(s -> s.strip().toLowerCase(Locale.ROOT)).distinct().toList());
        long highest = 0;
        var category = HotspotCategory.OTHER;
        for (var rule : RULES) {
            long score = rule.terms().matcher(text).results().count();
            if (score > highest) {
                highest = score;
                category = rule.category();
            }
        }
        return category;
    }
}
