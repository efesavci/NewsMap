# Publisher feeds outside Europe and North America

NM-043, checked on 28 December 2026. This is research only. No source is enabled by this document.

## What was checked

Each source was judged against what NewsMap does: poll a feed automatically, store its entries, compute embeddings from them, and show a headline, a short excerpt, the source name and a link to the original on a web page. It assumes feed text only, no article-page requests, and no ads or paid access. If NewsMap ever becomes commercial, the non-commercial sources below have to be removed.

- Terms, robots.txt and feeds were read through a web fetch tool, often from a stored copy one or two days old. Longer lags are noted. The tool summarises pages, so read the linked terms once more before enabling a source.
- Description lengths are estimates.
- Update rates come from one look at each feed over Christmas. They are probably lower than normal.
- Notes on ownership and editorial line are general knowledge, not checked here.
- This is a reading of the published terms, not legal advice.

## Ready to enable

The terms allow the use, and robots.txt allows the feed address.

| Source | Region | Feed | Terms | Quality | Rate seen |
| --- | --- | --- | --- | --- | --- |
| MercoPress | South America, South Atlantic | `https://en.mercopress.com/rss/` | [Feeds page](https://en.mercopress.com/feeds) welcomes webmasters to include its news if the link to the original is kept. [robots.txt](https://en.mercopress.com/robots.txt) blocks nothing | Hard news on politics, economy and security. Descriptions of about 100 to 450 characters, none empty. Categories name countries | 10 entries, 24 to 27 December, about 3 to 4 a day |
| Agência Brasil, English | Brazil | `https://agenciabrasil.ebc.com.br/en/rss/ultimasnoticias/feed.xml` | [About page](https://agenciabrasil.ebc.com.br/en/about) allows free reproduction with credit. Partner-agency items and some photos are excluded. [robots.txt](https://agenciabrasil.ebc.com.br/robots.txt) asks for 10 seconds between requests | Public broadcaster. The full article is in the description | The site had 6 English stories on 24 December. The feed copy seen was from 26 October, so check that it is current |
| Global Voices | Worldwide, with regional feeds | `https://globalvoices.org/feed/` | [CC BY 3.0](https://globalvoices.org/about/global-voices-attribution-policy/): credit the author, link the story and the licence. [robots.txt](https://globalvoices.org/robots.txt) asks for 10 seconds between requests | Features and context, rarely breaking news. Summary of about 160 to 220 characters plus full text | At least 7 entries from 21 to 26 December. The Middle East feed had about 4 in the last month |

## Usable with conditions

Permission exists, but it has a limit or a conflict that Efe should accept first.

| Source | Region | Feed | Condition | Quality | Rate seen |
| --- | --- | --- | --- | --- | --- |
| allAfrica | Africa | `https://allafrica.com/tools/headlines/rdf/africa/headlines.rdf` or `.../latest/...` | [RSS page](https://allafrica.com/misc/tools/rss.html) offers the headline feeds to websites free, with credit and a link to its home page. Its [copyright page](https://allafrica.com/misc/info/copyright.html) otherwise requires written permission, also from the original outlet. Safest use: headline, credit and link, no excerpt | Aggregates over 100 outlets, such as Premium Times and Daily Maverick. The outlet is usually named in brackets in the description. Mixed quality, with some press releases. 4 of 30 entries were digests with no summary | Africa feed: 30 entries in 4 days. Latest feed: 29 of 31 entries were from one day, so a slow poll can miss items |
| Jerusalem Post, Middle East | Middle East | `https://www.jpost.com/rss/rssfeedsmiddleeastnews.aspx` | [Terms](https://www.jpost.com/landedpages/termsofservice.aspx) allow a website built on the feed if nothing outside the feed is shown. They also say personal and non-commercial use, and ban automated parsing and caching in general | Israeli daily. One-sentence summaries of about 100 to 200 characters. Should not be the only source from the region | 30 entries in 3 days, about 10 a day |
| Mongabay | Asia, Africa, Latin America | `https://news.mongabay.com/feed/` | Articles are [CC BY-ND 4.0](https://news.mongabay.com/copyright/creative-commons/): no edits or translations. Its [general terms](https://news.mongabay.com/terms/) are stricter where no licence is stated. Robots.txt asks for 10 seconds between requests | Strong reporting, environment only. Some entries have no single place | At least 26 entries in 2.5 days |
| Eurasianet | Central Asia, Caucasus | `https://eurasianet.org/rss` | [CC BY-ND 4.0](https://www.eurasianet.org/about/reposting). [robots.txt](https://eurasianet.org/robots.txt) allows reference use and forbids AI training | Descriptions are only 24 to 69 characters, so close to headline-only | 10 entries in 11 days |
| The New Humanitarian | Africa, Asia, Middle East | `https://www.thenewhumanitarian.org/rss/all.xml` | CC BY-NC-ND 4.0 for [most articles](https://www.thenewhumanitarian.org/republish-article/262937): non-commercial, no edits. [robots.txt](https://www.thenewhumanitarian.org/robots.txt) allows reference use and forbids AI training | Conflict and disaster analysis. Descriptions of 61 to 137 characters | 10 entries in 11 days |

NewsMap computes embeddings with a finished model and does not train on articles, so the training reservations do not rule out its current use. Any future fine-tuning on stored text must leave these sources out.

## Ask for permission first

These would fill the largest gaps, but the terms are silent or the feed is blocked for general crawlers.

| Source | Region | Why it is worth asking | What is missing |
| --- | --- | --- | --- |
| Focus Taiwan (CNA) | East Asia | About 15 stories a day with 88 to 255 character summaries. [Publishes a feed](http://feeds.feedburner.com/rsscna/engnews) | No reuse terms on its [About page](https://focustaiwan.tw/aboutus), only a copyright line. [robots.txt](https://focustaiwan.tw/robots.txt) allows AI input but not training |
| The New Arab | Middle East | At least 22 stories in 16 hours, with 110 to 175 character summaries. [Publishes a feed](https://www.newarab.com/rss) | No terms found for the English site. Its Arabic sister site [allows](https://www.alaraby.co.uk/termofservice) up to 250 characters with a link, but that page covers only itself |
| Enab Baladi | Syria | Independent Syrian newsroom. [Feed](https://english.enabbaladi.net/feed/) has full text, at least 5 entries in a day | Only a [copyright notice](https://english.enabbaladi.net/about-us) |
| RFE/RL | Central Asia, Iran, Afghanistan, Caucasus | Feeds [per country](https://www.rferl.org/rssfeeds). [Terms](https://about.rferl.org/use-our-content) allow text reuse with a link and credit, but not syndication or AI training | Every feed is under `/api/`, which [robots.txt](https://www.rferl.org/robots.txt) disallows |
| InSight Crime | Latin America | [Feeds per country](https://insightcrime.org/uncategorized/rss-feeds/), good place detail. 11 entries in 26 days | No reuse terms found |
| GroundUp | South Africa | Strong local reporting | New articles [need permission](https://groundup.org.za/licence-change/) since 1 April 2026, usually free. Feed not checked |
| ISS Today | Africa | Security analysis under [CC BY 4.0](https://issafrica.org/terms-of-use) | Terms allow only the interfaces the site provides. No feed was found and robots.txt could not be read |

## Not compatible

| Source | Reason |
| --- | --- |
| CNA (Channel NewsAsia) | [Feed terms](https://www.cna.id/rssterms): personal use, no redistribution. Read on its Indonesian site |
| Nikkei Asia | [Feed terms](https://info.asia.nikkei.com/rss): personal headline viewing only |
| RNZ Pacific | [Terms](https://www.rnz.co.nz/about/legal) forbid using the feeds to aggregate content, and data mining |
| India TV | [Feed terms](https://www.indiatvnews.com/rssfeed) allow no editing and no page between the feed and the article. The event panel is such a page |
| Indonesia Business Post | [Feed terms](https://indonesiabusinesspost.com/rss-term-of-service): personal use, and no aggregation that substitutes for the site |
| The Conversation Africa | [Guidelines](https://theconversation.com/africa/republishing-guidelines) forbid systematic republishing, and robots.txt blocks AI agents |
| Radio Free Asia | [Terms](https://www.rfa.org/english/about/terms-of-use/) forbid automated access. Feed use is personal and educational |
| Premium Times | [Terms](https://www.premiumtimesng.com/terms-and-conditions): personal use only. Reachable through allAfrica |
| Middle East Eye | [Terms](https://www.middleeasteye.net/terms-and-conditions) forbid republishing without written permission |
| Times of Israel | [Terms](https://timesofisrael.com/terms/): personal use only |
| Gulf News | [Terms](https://gulfnews.com/about-gulf-news/term-conditions): personal use only |
| TimesLIVE | [Terms](https://www.timeslive.co.za/pages/terms/): personal use only |
| Inter Press Service | [Paid or agreed reprints](https://www.ipsnews.net/reprinting-articles/) only |
| +972 Magazine | [Terms](https://www.972mag.com/terms-of-service/) forbid scraping and say nothing about feeds |
| News24 | robots.txt refused the check of its terms |

Usable terms were not found for Yonhap, The Hindu, Dawn, SCMP, Rappler, The Straits Times, Times of India, Anadolu, Arab News, Daily Maverick or Nation Africa. They stay unassessed.

## Existing source: UN News

UN News offers RSS on its [feeds page](https://news.un.org/en/rss-feeds), including feeds by region. Its [robots.txt](https://news.un.org/robots.txt) disallows `*/news/` for general crawlers and allows `/feed/subscribe/` only for Google's feed fetcher. A feed address that contains `/news/` is therefore blocked for NewsMap if robots.txt is applied to feeds. Check the exact address before moving UN News to RSS.

## Feed handling these sources need

- **Links:** MercoPress adds `utm_` parameters. Remove them before deduplication, or one story can appear under two addresses.
- **Descriptions:** Agência Brasil and Jerusalem Post put HTML, images or tracking pixels in the description. Strip the markup and cut the excerpt.
- **Full text:** Global Voices, Enab Baladi and Mongabay use `content:encoded`. Use it for matching, not display.
- **Dates:** The New Humanitarian writes two-digit years, such as `Tue, 22 Dec 26`.
- **Pacing:** Global Voices, Agência Brasil and Mongabay ask for 10 seconds between requests to the same site.
- **Credit:** allAfrica needs the original outlet's name as well as its own. Global Voices needs the author and the licence.
- **User agent:** `Constants.USER_AGENT` still has a placeholder contact address. Publishers need a real one.

## Recommendation

1. Enable MercoPress, Global Voices and Agência Brasil English after the RSS-only work is merged and each feed passes one live check.
2. Add allAfrica as headline and link only. It is the only broad African source found that offers its feed to websites.
3. Ask Focus Taiwan and The New Arab for permission. Without them, East Asia has no daily source and the Middle East has only Jerusalem Post, with conditions.

South and Southeast Asia remain a gap. Mongabay and Global Voices cover them only in part.
