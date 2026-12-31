// Helpers for content tests that check claims against the real repository files.
// This file lives at ui/src/test, so the project root (ch26-platform-api) is three levels up.
import { existsSync, readFileSync, statSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
export const PROJECT_ROOT = resolve(here, '..', '..', '..');

export function projectPath(rel: string): string {
  return resolve(PROJECT_ROOT, rel);
}

export function readProjectFile(rel: string): string {
  return readFileSync(projectPath(rel), 'utf8');
}

export function projectPathExists(rel: string): boolean {
  return existsSync(projectPath(rel));
}

export function isDirectory(rel: string): boolean {
  return existsSync(projectPath(rel)) && statSync(projectPath(rel)).isDirectory();
}

/** Collapses runs of whitespace so an excerpt matches a file regardless of indentation changes. */
export function squash(text: string): string {
  return text.replace(/\s+/g, ' ').trim();
}
