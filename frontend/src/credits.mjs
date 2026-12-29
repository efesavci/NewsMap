// Publishers whose Creative Commons licence asks for the author and the licence next to their work.
// Every source in configs/feeds that relies on such a licence needs an entry here.
const LICENCES = {
  'eurasianet.org': ['CC BY-ND 4.0', 'https://creativecommons.org/licenses/by-nd/4.0/'],
  'globalvoices.org': ['CC BY 3.0', 'https://creativecommons.org/licenses/by/3.0/'],
  'oc-media.org': ['CC BY-NC 4.0', 'https://creativecommons.org/licenses/by-nc/4.0/'],
  // Its footer names no version, so the link goes to the publisher's own statement.
  'prachataienglish.com': ['CC BY-NC', 'https://prachataienglish.com/about'],
  'scidev.net': ['CC BY 2.0', 'https://creativecommons.org/licenses/by/2.0/'],
};

export function credit(article) {
  const licence = LICENCES[(article?.source || '').toLowerCase().replace(/^www\./, '')];
  return licence ? { author: article.author || '', licence: licence[0], url: licence[1] } : null;
}
