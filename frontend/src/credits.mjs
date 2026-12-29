// The server names the licence of a report whose publisher asks for a credit. See Credits.java.
export function credit(article) {
  if (!article?.licence || !/^https:\/\//.test(article.licenceUrl || '')) return null;
  return { author: (article.author || '').trim(), licence: article.licence, url: article.licenceUrl };
}

// Quotes with their report. Left out, as on the server, when the report is not shown or lacks an author it must credit.
export function locationQuotes(evidence, articles) {
  return (evidence || []).map(item => ({ ...item, article: item.articleId && (articles || []).find(a => a.articleId === item.articleId) }))
    .filter(({ article }) => article && (!article.licence || credit(article)?.author));
}
