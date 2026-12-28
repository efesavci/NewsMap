# Paused sources

The crawler reads only the `.json` files directly in `configs/newsConfigs/`, so it makes no request to the sources in this folder. AP, BBC and DW were paused on 27 December 2026, Al Jazeera on 28 December 2026.

| Source | Reason |
| --- | --- |
| Al Jazeera | Its robots.txt comments prohibit scraping by automated means and text and data mining without written permission |
| AP | Answers the crawler with 403. Its terms require written permission for automated access |
| BBC | Its robots.txt comments rule out scraping, crawling and text and data mining |
| DW | Its robots.txt comments prohibit automated scraping without written permission |

To resume a source, get its permission first, then move its file back up one folder.
