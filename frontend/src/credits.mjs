// The server names the licence of a report whose publisher asks for a credit. See Credits.java.
export function credit(article) {
  if (!article?.licence || !/^https:\/\//.test(article.licenceUrl || '')) return null;
  return { author: (article.author || '').trim(), licence: article.licence, url: article.licenceUrl };
}

// Quotes with their report. One that needs an author's credit and has no author is left out, as the server does.
export function locationQuotes(evidence, articles) {
  return (evidence || []).map(item => ({ ...item, article: (articles || []).find(a => a.articleId === item.articleId) }))
    .filter(({ article }) => !article?.licence || credit(article)?.author);
}
