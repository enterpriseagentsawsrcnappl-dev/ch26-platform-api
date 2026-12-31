import { describe, expect, it } from 'vitest';
import { GLOSSARY } from './glossary';
import { QUIZ } from './quizzes';
import { EXCERPTS, LAYOUT } from './codeExplainer';
import { TOOLS } from './tools';
import { ACCEPTANCE, IMPLEMENTED, NOT_EXERCISED } from './about';
import { isDirectory, projectPathExists, readProjectFile, squash } from '../test/project';

/** Every repo path named in a `where` string (tokens with a slash). */
function pathsIn(text: string): string[] {
  return (text.match(/[\w.-]+(?:\/[\w.-]+)+\.\w+/g) ?? []).filter((p) => !p.startsWith('http'));
}

describe('Term glossary content', () => {
  it('has at least 12 entries, each with a term, definition and location', () => {
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(12);
    for (const t of GLOSSARY) {
      expect(t.term.trim().length, t.term).toBeGreaterThan(0);
      expect(t.definition.trim().length, t.term).toBeGreaterThan(20);
      expect(t.where.trim().length, t.term).toBeGreaterThan(0);
    }
  });

  it('names only files that exist in the project', () => {
    for (const t of GLOSSARY) {
      for (const p of pathsIn(t.where)) {
        expect(projectPathExists(p), `${t.term}: ${p}`).toBe(true);
      }
    }
  });

  it('has unique terms', () => {
    const names = GLOSSARY.map((t) => t.term);
    expect(new Set(names).size).toBe(names.length);
  });
});

describe('Check My Understanding content', () => {
  it('has at least 7 questions, each with exactly four options and one correct answer index', () => {
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    for (const q of QUIZ) {
      expect(q.options, q.id).toHaveLength(4);
      expect(new Set(q.options).size, q.id).toBe(4);
      expect([0, 1, 2, 3], q.id).toContain(q.answer);
      expect(q.explanation.length, q.id).toBeGreaterThan(20);
    }
  });

  it('has unique question ids', () => {
    expect(new Set(QUIZ.map((q) => q.id)).size).toBe(QUIZ.length);
  });
});

describe('Code explainer content', () => {
  it('quotes each excerpt exactly from the file it names', () => {
    for (const x of EXCERPTS) {
      const source = squash(readProjectFile(x.file));
      expect(source.includes(squash(x.code)), `${x.id} in ${x.file}`).toBe(true);
    }
  });

  it('lists only paths that exist', () => {
    for (const f of LAYOUT) {
      const exists = f.file.endsWith('/') ? isDirectory(f.file) : projectPathExists(f.file);
      expect(exists, f.file).toBe(true);
    }
  });
});

describe('Tools & Frameworks content', () => {
  const pins: [string, string][] = [
    ['fastapi==0.169.0', 'FastAPI'],
    ['uvicorn==0.38.0', 'Uvicorn'],
    ['pydantic==2.14.4', 'Pydantic'],
    ['pydantic-settings==2.10.1', 'pydantic-settings'],
    ['pyjwt==2.15.1', 'PyJWT'],
    ['psycopg[binary]==3.3.11', 'psycopg (binary)'],
    ['mcp==1.30.0', 'MCP Python SDK (FastMCP)'],
    ['pytest==8.4.1', 'pytest'],
    ['httpx==0.29.0', 'httpx'],
    ['pytest-cov==6.2.1', 'pytest-cov'],
  ];

  it('gives each pinned Python package the version pyproject.toml pins', () => {
    const pyproject = readProjectFile('pyproject.toml');
    for (const [pin, name] of pins) {
      expect(pyproject.includes(pin), pin).toBe(true);
      expect(TOOLS.some((t) => t.name === name), name).toBe(true);
    }
  });

  it('gives each UI dependency the range ui/package.json declares', () => {
    const pkg = JSON.parse(readProjectFile('ui/package.json')) as { dependencies: Record<string, string>; devDependencies: Record<string, string> };
    const all = { ...pkg.dependencies, ...pkg.devDependencies };
    const rows: [string, string][] = [
      ['react', 'React'],
      ['react-router-dom', 'React Router'],
      ['vite', 'Vite'],
      ['vitest', 'Vitest'],
      ['typescript', 'TypeScript'],
    ];
    for (const [pkgName, toolName] of rows) {
      const entry = TOOLS.find((t) => t.name === toolName);
      expect(entry, toolName).toBeDefined();
      expect(entry?.version.includes(all[pkgName]), `${pkgName} ${all[pkgName]}`).toBe(true);
    }
  });

  it('contains no Azure, Redis, OpenTelemetry or LangChain entries', () => {
    const text = TOOLS.map((t) => `${t.name} ${t.role}`).join(' ');
    expect(/azure|redis|opentelemetry|langchain|langgraph/i.test(text)).toBe(false);
  });
});

describe('About this Project content', () => {
  it('quotes the README "Not exercised" list in full', () => {
    const readme = squash(readProjectFile('README.md'));
    for (const n of NOT_EXERCISED) {
      expect(readme.includes(squash(n.text)), n.label).toBe(true);
    }
  });

  it('has a status for each PRD acceptance criterion and the PRD exists in the book folder text', () => {
    expect(ACCEPTANCE).toHaveLength(4);
    for (const row of ACCEPTANCE) expect(row.statusText.length).toBeGreaterThan(0);
    expect(IMPLEMENTED.length).toBeGreaterThan(3);
    expect(readProjectFile('README.md')).toContain('PRD-CH26-PLATFORM-API');
  });
});
