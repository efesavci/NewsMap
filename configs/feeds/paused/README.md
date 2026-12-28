# Paused feeds

RSS-only mode reads only the `.json` files directly in `configs/feeds/`. It also refuses to start if one of them belongs to a publisher paused here or in `configs/newsConfigs/paused/`.

| Source | Reason |
| --- | --- |
| France 24 | Its [legal notice](https://francemediasmonde.com/legal-notice) forbids collecting content automatically and opts out of text and data mining |
| UN News | Its robots.txt disallows `*/news/`, which covers the feed address, and allows feeds only for Google's fetcher |

To resume a source, get its permission or confirm the rule has changed, then move its file up one folder.
