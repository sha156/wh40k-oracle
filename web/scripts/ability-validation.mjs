// Compare multisets so reordered clauses work, but missing repeated values do not.
// Preserve dice modifiers, signs, thresholds, ranges and distances as whole tokens.
export function values(text) {
  const normalized = text.normalize("NFKC").toUpperCase()
    .replace(/[−–‑]/g, "-").replace(/(?:英?寸|[″“”]|\bINCH(?:ES)?\b)/g, '"');
  const tokens = normalized.match(/[+-]?(?:\d*D\d+(?:\s*[+-]\s*\d+)?|\d+(?:\.\d+)?(?:\s*-\s*\d+)?)(?:\s*\+|\s*")?/g) ?? [];
  return tokens.map(value => value.replace(/\s/g, "")).sort();
}

export function normalizeKeywords(english, description, terms, unmatched) {
  const source = [...english.matchAll(/\[([^\]]+)\]/g)];
  let index = 0;
  const normalized = description.replace(/[【\[]([^】\]]+)[】\]]/g, (whole, word) => {
    const keyword = source[index++]?.[1];
    if (!keyword) throw new Error(`Unexpected keyword ${whole} in ${description}`);
    const base = keyword.replace(/\s+(?:D\d+|\d+)\+?$/i, "");
    const term = terms.get(base.toUpperCase());
    if (!term) {
      unmatched.add(`${keyword} → ${word}`);
      return whole;
    }
    const parameter = word.match(/(?:D\d+|\d+)\+?$/i)?.[0] ?? "";
    if (parameter !== keyword.slice(base.length).trim()) throw new Error(`Keyword mismatch: ${keyword} / ${word}`);
    return `【${term}${parameter}】`;
  });
  if (index !== source.length) throw new Error(`Missing brackets in ${description}`);
  return normalized;
}

export function validate(title, english, name, description) {
  if (!/\p{Script=Han}/u.test(name) || (english && !/\p{Script=Han}/u.test(description)) || (!english && description)) {
    return "missing Chinese or unexpected body";
  }
  for (const [source, translated] of [[title, name], [english, description]]) {
    const expected = values(source).join(" ");
    const actual = values(translated).join(" ");
    if (expected !== actual) return `expected [${expected}], got [${actual}]`;
  }
  return null;
}
