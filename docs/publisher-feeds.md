# Publisher feeds outside Europe and North America

NM-043 and NM-048, checked on 28 and 29 December 2026. Only the sources under "Enabled" are read.

## What was checked

Each source was judged against what NewsMap does: poll a feed automatically, store its entries, compute embeddings from them, and show a headline, a short excerpt, the source name and a link to the original on a web page. It assumes feed text only, no article-page requests, and no ads or paid access. If NewsMap ever becomes commercial, the non-commercial sources below have to be removed.

- Terms, robots.txt and feeds were read through a web fetch tool, often from a stored copy one or two days old. Longer lags are noted. The tool summarises pages, so read the linked terms once more before enabling a source.
- No feed was run through NewsMap. The first live run has to confirm each one.
- Description lengths are estimates.
- Update rates come from one look at each feed over Christmas. They are probably lower than normal.
- Notes on ownership and editorial line are general knowledge, not checked here.
- This is a reading of the published terms, not legal advice.

## Enabled

Each publisher offers the feed itself, robots.txt allows the feed address, and its terms are met by what the event panel shows today: the headline, the source and a link to the original. For Creative Commons sources it also shows the author and the licence.

How the credit works:

- A source with a `licence` in its feed file gets the credit. The same file is read for stored and saved reports, so moving a source to `waiting/` or `paused/` does not remove it.
- Quotes used as location evidence come after their author and link, and are marked as excerpts.
- If the feed names no author, the headline, source, link and licence stay, but the server sends no excerpt or quote.
- A quote whose report is not in the event is not sent, and the panel does not show one whose report is outside the chosen time range.
- Mail addresses, web addresses and account names such as "eng editor 1" do not count as authors. Names are stored only for sources with a licence.
- `/api/articles` returns no article text.

| Source | Region | Terms | Feed | Rate seen |
| --- | --- | --- | --- | --- |
| MercoPress | South America, South Atlantic | [Feeds page](https://en.mercopress.com/feeds) welcomes webmasters to include its news if the link to the original is kept | Descriptions of about 100 to 450 characters | 3 to 4 a day |
| SAnews | South Africa | [User policy](https://www.sanews.gov.za/content/user-policy): "All media are welcome to utilise SA Government News Agency's content" with credit | Full text. Government agency, so official news only | 2 to 4 a day |
| Global Voices | Worldwide | [Feeds page](https://globalvoices.org/feeds/) welcomes embedding its feeds on other websites. Republished posts also need the author named ([CC BY 3.0](https://globalvoices.org/about/global-voices-attribution-policy/)) | Full text. Features more than breaking news. "Guest Contributor" does not count as an author | About 1 a day |
| JusticeInfo | Worldwide, war crimes and transitional justice | [Terms](https://www.justiceinfo.net/en/terms-and-conditions) allow free republishing with the source named and a link, not for commercial use and not for AFP dispatches. Those carry the byline "AFP" and the category "AFP News Feed", and both are filtered out | Full text. Specialist, often about past events | 5 in 7 days |
| Prachatai English | Thailand, Myanmar | [CC BY-NC](https://prachataienglish.com/about) in the footer | Full text. The feed names an account ("eng editor 1"), not a person, so excerpts are never shown | About 10 in 6 days |
| OC Media | Georgia, Armenia, Azerbaijan | [CC BY-NC 4.0](https://oc-media.org/pages/terms-of-use), feed linked from the same page | Full text. Paid content, podcasts, opinion and the daily brief are left out by category, and paid content also by its byline | About 8 news reports on 25 December |
| SciDev.Net | Africa, Asia, Latin America | [CC BY 2.0](https://www.scidev.net/global/media) | 18 of 20 entries have 62 to 247 characters. Only news and features are kept | About 2 to 3 a week |
| Eurasianet | Central Asia, Caucasus | [CC BY-ND 4.0](https://www.eurasianet.org/about/reposting). [robots.txt](https://eurasianet.org/robots.txt) allows reference use and forbids AI training | Descriptions of only 24 to 69 characters, so close to headline-only. About half name no author. Partner posts and the China-Central Asia Monitor are left out, because the licence may not cover them | About 1 a day |

These permissions depend on three things:

- **NewsMap stays non-commercial.** JusticeInfo, Prachatai and OC Media forbid commercial use. Switch them off before adding ads, payments or paid access.
- **Text is shown unchanged.** Eurasianet forbids adaptations. Creative Commons says an unchanged excerpt [is usually not an adaptation](https://creativecommons.org/faq/). Do not add generated summaries or translations.
- **No training on Eurasianet.** NewsMap runs a finished embedding model. Any fine-tuning on stored text must leave it out.

## Ready, waiting for a condition

These have a file in `configs/feeds/waiting/`, which is not read. Both need permission.

| Source | Region | Terms | Feed | Rate seen |
| --- | --- | --- | --- | --- |
| Mongabay | Asia, Africa, Latin America | [CC BY-ND 4.0](https://news.mongabay.com/copyright/creative-commons/). It also forbids republishing "behind paywalls or registration requirements", and the map asks visitors to sign in. Its [general terms](https://news.mongabay.com/terms/) are stricter, but only where no licence is stated | Long excerpts. Environment only, and some entries have no single place | About 10 a day |
| The New Humanitarian | Africa, Asia, Middle East | [CC BY-NC-ND 4.0](https://www.thenewhumanitarian.org/republish-article/262937), only for stories with a "republish this article" link, mostly from 2023 on. The feed does not show which have it. The rules also ask for a tracking pixel, so ask for permission. [robots.txt](https://www.thenewhumanitarian.org/robots.txt) as for Eurasianet | Descriptions of 61 to 137 characters. Crisis analysis | About 1 a day |

Both forbid adaptations, and The New Humanitarian also forbids commercial use and AI training.

## Off, waiting for a decision or a check

| Source | Region | Why it is off |
| --- | --- | --- |
| allAfrica | Africa | Its [RSS page](https://allafrica.com/misc/tools/rss.html) offers the headline feeds to websites free, with credit. Its [copyright page](https://allafrica.com/misc/info/copyright.html) requires written permission, also from the original outlet. Storing and embedding the text is not settled. Aggregates over 100 outlets. 30 entries in 4 days in the Africa feed |
| Jerusalem Post, Middle East | Middle East | [Terms](https://www.jpost.com/landedpages/termsofservice.aspx) allow a website built on the feed, but also ban automated parsing and caching. 30 entries in 3 days |
| Agência Brasil | Brazil | [About page](https://agenciabrasil.ebc.com.br/en/about) allows free reproduction with credit, but the owner's [portal terms](https://www.ebc.com.br/termos-de-uso-e-condicoes-gerais-do-portal-da-ebc) say personal use. Its [feed list](https://agenciabrasil.ebc.com.br/feed/) has Portuguese feeds only, and the English feed copy seen ended on 25 October |
| Middle East Monitor | Middle East | CC BY-NC-SA 4.0 "unless otherwise stated", but many reports come from Anadolu, which the licence may not cover. Advocacy outlet. At least 36 entries in a day |
| Dialogue Earth | Asia, Latin America | [CC BY-NC-ND 4.0](https://dialogue.earth/en/republishing/), with a two-day wait and a request for readership figures |
| China Digital Times | China | [Allows excerpts](https://chinadigitaltimes.net/?p=149373) with credit and a link, but its robots.txt gives conflicting rules for `/feed/` |
| Taiwan foreign ministry | Taiwan | [Open Government Data License](https://data.gov.tw/en/datasets/86238) and a working feed. Press releases rather than reporting, and robots.txt could not be read |
| Africanews | Africa | Its [widgets page](https://www.africanews.com/page/widgets/) offers the feed free, and robots.txt allows it, but its [terms](https://www.africanews.com/page/terms), shared with Euronews, limit material to personal use and forbid storing quantities in a database. 50 entries in 4 days with 80 to 290 character summaries. The best candidate for daily Africa news |
| MENAFN | Middle East | Its [feeds page](https://menafn.com/Rss) encourages use with credit and without full text, but its [terms](https://menafn.com/MF/Mf_Terms) forbid automated downloading and public display without permission. Mixes agency reports with many press releases. About 100 entries in half a day |
| Korea.net | South Korea | Government news with [working feeds](https://www.korea.net/Others/Subscribe-to-Koreanet/RSS-Service), about 1 a day in the policy feed. No reuse terms found |
| Press Information Bureau | India | [Copyright policy](https://www.pib.gov.in/content/102_2_Copyright-Policy.aspx?reg=3&lang=1) allows free reproduction with the source named. Press releases only. robots.txt could not be read and only Hindi feeds were seen |
| Voice of America | Africa, Middle East, Asia | [Own material is public domain](https://www.voaafrica.com/p/8177.html), agency reports are not. The Africa and Middle East [feeds](https://www.voanews.com/rssfeeds) have had no new story since March 2025. Worth another look if they resume |
| Asia Pacific Report | Pacific | Its [about page](https://asiapacificreport.nz/about/) and footer name two different licences. Most entries are opinion or come from other outlets such as RNZ Pacific, which the licence may not cover |
| Agência Pública | Brazil | [CC BY-ND 4.0](https://apublica.org/republish-our-stories/), but stories "must not be cut". About two English pieces a month, mostly opinion, and no English feed found |
| Peoples Dispatch | Latin America, worldwide | [CC BY-SA 4.0](https://peoplesdispatch.org/region-latin-america/) in the footer. Advocacy outlet, and no feed link found |
| PARI | India | [CC BY-NC-ND 4.0](https://ruralindiaonline.org/pages/copyright). Long features, not news. Feed not checked |

## Ask for permission first

These would fill the largest gaps, but the terms are silent or the feed is blocked for general crawlers.

| Source | Region | Why it is worth asking | What is missing |
| --- | --- | --- | --- |
| Radio Tamazuj | South Sudan, Sudan | The best fit found so far. Independent newsroom, 12 stories in 36 hours, named places, summaries of 80 to 121 characters. [Publishes a feed](https://radiotamazuj.org/en/rss/news.xml), and robots.txt allows it | Its pages disagree. The [disclaimer](https://www.radiotamazuj.org/en/disclaimer) encourages media in South Sudan "and elsewhere" to republish with credit, but the [about page](https://www.radiotamazuj.org/en/about-us) asks outlets in other countries for permission |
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
| Philippine News Agency | [Terms](https://www.pna.gov.ph/terms-of-use): personal use, up to 50 articles a day |
| IWPR | [Written permission](https://iwpr.net/engage/republishing) needed first |
| Ynetnews | [Feed terms](https://www.ynetnews.com/articles/0,7340,L-3124381,00.html): private use, and no page between the feed and the article |
| All India Radio | [Copyright policy](https://www.newsonair.gov.in/copyright-policy): written permission needed |
| News24 | robots.txt refused the check of its terms |

Usable terms were not found for Yonhap, The Hindu, Dawn, SCMP, Rappler, The Straits Times, Times of India, Anadolu, Arab News, Daily Maverick or Nation Africa. They stay unassessed.

## Existing source: UN News

Paused in `configs/feeds/paused/`, because its [robots.txt](https://news.un.org/robots.txt) disallows `*/news/`, which covers the feed address.

## Coverage and next steps

With Euronews, The Guardian and The Independent, 11 sources are on. The target is 15 to 20, so the rest needs permissions.

- **Middle East:** the largest gap. No daily source with clear permission was found. The New Arab, MENAFN and Enab Baladi are worth asking.
- **East Asia:** nothing daily. Focus Taiwan is worth asking.
- **South Asia:** only what Global Voices and SciDev.Net bring.
- **Africa outside South Africa:** Radio Tamazuj would cover South Sudan and Sudan daily. Africanews or allAfrica would cover more once their terms are settled.

`Constants.USER_AGENT` still has a placeholder contact address. Publishers need a real one, above all before a permission request.
