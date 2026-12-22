// Confere, no texto das páginas, o que o navegador só mostraria com os dados fora do ar.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { test } from 'node:test';

const PAGES = new URL('../pages/', import.meta.url);
const pages = readdirSync(PAGES, { recursive: true }).filter((file) => file.endsWith('.md'));
const PROFILE = 'vereadores/[vereador_id].md'; // só monta o conteúdo com as duas consultas principais prontas
const PROFILE_BASE = ['vereador_info', 'vereador_kpis'];

const list = (text) => text.split(',').map((name) => name.trim());

function parts(file) {
	const source = readFileSync(new URL(encodeURI(file), PAGES), 'utf8');
	const queries = [...source.matchAll(/^```sql (\w+)/gm)].map((match) => match[1]);
	const body = source.replace(/^```sql[\s\S]*?^```$/gm, '').replace(/<script>[\s\S]*?<\/script>/, '');
	return { queries, body };
}

/** Consultas usadas soltas no texto, fora de fill`...`, sem um WhenLoaded que espere por elas. */
function unguarded(body) {
	const found = [];
	const open = [];
	for (const [token, waited, value, each] of body.matchAll(/<WhenLoaded queries=\{\[([^\]]*)\]\}>|<\/WhenLoaded>|(?<![=$])\{(?:Number\()?(\w+)\[0\]|\{#each (\w+) as/g)) {
		const name = value ?? each;
		if (waited !== undefined) open.push(list(waited));
		else if (token === '</WhenLoaded>') open.pop();
		else if (!open.flat().includes(name)) found.push(name);
	}
	return found;
}

for (const file of pages) {
	const { queries, body } = parts(file);

	test(`${file}: um aviso só, com todas as consultas que a página mostra`, () => {
		const notices = [...body.matchAll(/<DataNotice queries=\{\[([^\]]*)\]\}/g)];
		assert.equal(notices.length, 1);
		const rest = body.replace(notices[0][0], '').replace(/(?:name|table)="\w+"/g, '');
		const shown = queries.filter((name) => new RegExp(`\\b${name}\\b`).test(rest));
		const expected = file === PROFILE ? shown.filter((name) => !PROFILE_BASE.includes(name)) : shown;
		assert.deepEqual(list(notices[0][1]).sort(), expected.sort());
	});

	// No perfil, o conteúdo só é montado depois das duas consultas principais.
	const ready = file === PROFILE ? PROFILE_BASE : [];

	test(`${file}: nenhum valor solto no texto`, () => {
		assert.deepEqual(unguarded(body).filter((name) => !ready.includes(name)), []);
	});

	test(`${file}: todo gráfico espera a sua consulta`, () => {
		for (const [chart, data] of body.matchAll(/<(?:Bar|Area|Line)Chart\s+data=\{(\w+)\}/g)) {
			const before = body.slice(0, body.indexOf(chart)).trimEnd();
			assert.ok(before.endsWith(`<WhenLoaded queries={[${data}]}>`), data);
		}
	});
}

test('a conferência acha valor solto e aceita o protegido', () => {
	assert.deepEqual(unguarded('<p>{a[0]?.x}</p>'), ['a']);
	assert.deepEqual(unguarded('{#each a as row}<li>{row.x}</li>{/each}'), ['a']);
	assert.deepEqual(unguarded('title="Em {a[0]?.x}"'), ['a']);
	assert.deepEqual(unguarded('<WhenLoaded queries={[b]}>{a[0]?.x}</WhenLoaded>'), ['a']);
	assert.deepEqual(unguarded('<WhenLoaded queries={[a, b]}>{a[0]?.x}</WhenLoaded>'), []);
	assert.deepEqual(unguarded('{fill`Em ${a[0]?.x}`} value={a[0]?.x}'), []);
});
