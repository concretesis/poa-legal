import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';
import { PAGE_NAMES, buildTrail } from '../components/breadcrumbs.js';

const pagesDir = new URL('../pages/', import.meta.url);

test('a trilha usa o título de cada página do menu', () => {
	const sections = readdirSync(pagesDir)
		.filter((name) => !name.startsWith('+') && name !== 'index.md')
		.map((name) => name.replace(/\.md$/, ''));
	assert.deepEqual(Object.keys(PAGE_NAMES).sort(), sections.sort());
	for (const section of sections) {
		const single = new URL(`${section}.md`, pagesDir);
		const source = readFileSync(existsSync(single) ? single : new URL(`${section}/index.md`, pagesDir), 'utf8');
		assert.equal(source.match(/^title: "?(.+?)"?$/m)[1], PAGE_NAMES[section]);
	}
});

test('a trilha é a mesma com ou sem barra no fim do endereço', () => {
	const expected = [
		{ name: 'Início', href: '/' },
		{ name: 'Votações', href: null }
	];
	assert.deepEqual(buildTrail('/votacoes'), expected);
	assert.deepEqual(buildTrail('/votacoes/'), expected);
});

test('no perfil, a trilha leva de volta à lista de vereadores', () => {
	assert.deepEqual(buildTrail('/vereadores/jose-freitas/').at(-1), { name: 'Vereadores', href: '/vereadores' });
});

test('a página inicial não tem trilha', () => {
	assert.deepEqual(buildTrail('/'), []);
});

test('decimais montados no SQL saem com vírgula', () => {
	for (const file of readdirSync(pagesDir, { recursive: true }).filter((name) => name.endsWith('.md'))) {
		readFileSync(new URL(file.split('/').map(encodeURIComponent).join('/'), pagesDir), 'utf8')
			.split('\n')
			.filter((line) => /printf\('[^']*%\.\d+f/.test(line))
			.forEach((line) => assert.match(line, /replace\(printf\(/, `${file}: ${line.trim()}`));
	}
});
