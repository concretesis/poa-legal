import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';

const pagesDir = new URL('../pages/', import.meta.url);
const pages = readdirSync(pagesDir, { recursive: true }).filter((file) => file.endsWith('.md'));

test('toda página tem título e descrição próprios para a prévia do link', () => {
	assert.ok(pages.length > 0);
	for (const file of pages) {
		const source = readFileSync(new URL(file.split('/').map(encodeURIComponent).join('/'), pagesDir), 'utf8');
		const frontmatter = source.split('---')[1];
		if (source.includes('<PageMeta')) {
			// Com "title" no frontmatter, o Evidence repetiria as tags do PageMeta.
			assert.doesNotMatch(frontmatter, /^title:/m, `${file}: tire "title" do frontmatter`);
			continue;
		}
		assert.match(frontmatter, /^description: .*independente/m, `${file}: falta "description"`);
		assert.match(frontmatter, /^og:\n {2}title: .*POA Legal/m, `${file}: falta "og.title"`);
	}
});
