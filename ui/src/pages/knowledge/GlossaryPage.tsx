import { useMemo, useState } from 'react';
import { GLOSSARY, type GlossaryTerm } from '../../content/glossary';
import { Card, EmptyState } from '../../components/ui';

/** Case-insensitive match on term, definition or location. An empty query matches everything. */
export function filterGlossary(items: GlossaryTerm[], query: string): GlossaryTerm[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter((t) => `${t.term} ${t.definition} ${t.where}`.toLowerCase().includes(q));
}

/** Groups terms by their first letter, alphabetically. */
export function groupByLetter(items: GlossaryTerm[]): [string, GlossaryTerm[]][] {
  const sorted = [...items].sort((a, b) => a.term.localeCompare(b.term, 'en', { sensitivity: 'base' }));
  const map = new Map<string, GlossaryTerm[]>();
  for (const item of sorted) {
    const letter = item.term.charAt(0).toUpperCase();
    map.set(letter, [...(map.get(letter) ?? []), item]);
  }
  return [...map.entries()];
}

export function GlossaryPage() {
  const [query, setQuery] = useState('');
  const shown = useMemo(() => filterGlossary(GLOSSARY, query), [query]);
  const groups = useMemo(() => groupByLetter(shown), [shown]);

  return (
    <>
      <Card delay={0}>
        <div className="row spread">
          <div>
            <p className="small muted">
              {GLOSSARY.length} terms from this API, each with where it appears in the code.
            </p>
            <p className="small muted" aria-live="polite">{shown.length} term(s) shown</p>
          </div>
          <div className="search-box" style={{ minWidth: 260, flex: 1, maxWidth: 420 }}>
            <label htmlFor="glossary-search" className="sr-only">Search terms</label>
            <input id="glossary-search" type="search" placeholder="Search terms" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
        </div>
      </Card>

      {groups.length === 0 && <EmptyState title="No matching terms" text="Try another word." icon="glossary" />}

      {groups.map(([letter, terms]) => (
        <section key={letter} aria-label={`Terms starting with ${letter}`}>
          <h2 className="letter-head">{letter}</h2>
          <div className="grid grid-2">
            {terms.map((t, i) => (
              <article key={t.term} className="card enter" style={{ animationDelay: `${Math.min(i * 40, 400)}ms` }}>
                <h3>{t.term}</h3>
                <p>{t.definition}</p>
                <p className="small muted">
                  <strong>Where it appears here:</strong> <code className="wrap-text">{t.where}</code>
                </p>
              </article>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
