interface Searchable {
  title: string;
  artist: string;
}

export function searchTerms(query: string): string[] {
  return normalize(query).split(/\s+/).filter(Boolean);
}

export function matchesSong(item: Searchable, terms: readonly string[]): boolean {
  const text = normalize(`${item.title} ${item.artist}`);
  return terms.every(term => text.includes(term));
}

function normalize(value: string): string {
  return value.normalize('NFKC').toLocaleLowerCase();
}
