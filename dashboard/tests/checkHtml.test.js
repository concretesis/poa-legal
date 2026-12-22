import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PROFILE_TABLES, pageProblems, siteProblems } from '../scripts/check-html.mjs';

const head = (title, route, description = title) =>
	`<title>${title}</title><meta name="description" content="${description}"><link rel="canonical" href="https://x.test/${route}/">`;
const table = (name, body = '<tr><th scope="row">A</th><td>1</td></tr>', rows = body.split('</tr>').length - 1) =>
	`<table class="t" data-table="${name}" data-rows="${rows}"><caption>Dados</caption><thead><tr><th scope="col">N</th><th scope="col">V</th></tr></thead><tbody>${body}</tbody></table>`;
const summary = '<p data-profile-summary>Fulana (X) faltou a 1 das 9 sessões, segundo dados da Câmara Municipal de Porto Alegre.</p>';
const profile = ({ title = 'Fulana', slug = 'a', text = summary, tables = PROFILE_TABLES.map((name) => table(name)).join('') } = {}) =>
	`${head(title, `vereadores/${slug}`)}<h1>Fulana</h1>${text}${tables}`;

test('perfil completo passa, também com aviso no lugar de tabela sem registro', () => {
	assert.deepEqual(pageProblems('vereadores/a', profile()), []);
	const empty = PROFILE_TABLES.map((name) => `<p data-empty-table="${name}">Sem registros.</p>`).join('');
	assert.deepEqual(pageProblems('vereadores/a', profile({ tables: empty })), []);
});

test('perfil sem resumo falha', () => {
	assert.match(pageProblems('vereadores/a', profile({ text: '' })).join(), /sem o resumo/);
});

test('tabela sem linhas, só com Loading ou ausente falha', () => {
	const others = PROFILE_TABLES.slice(1).map((name) => table(name)).join('');
	const first = PROFILE_TABLES[0];
	assert.match(pageProblems('vereadores/a', profile({ tables: table(first, '<tr></tr><tr></tr>') + others })).join(), /sem linhas/);
	assert.match(pageProblems('vereadores/a', profile({ tables: table(first, '<tr><td>Loading...</td></tr>') + others })).join(), /Loading/);
	assert.match(pageProblems('vereadores/a', profile({ tables: others })).join(), /ausente/);
	assert.match(pageProblems('partidos', head('P', 'partidos')).join(), /"resumo_partidos" ausente/);
});

test('undefined, NaN e null falham no texto visível, não em scripts nem dentro de palavras', () => {
	for (const word of ['undefined', 'NaN', 'null']) {
		assert.match(pageProblems('x', `${head('X', 'x')}<p>valor ${word}</p>`).join(), /valor quebrado/);
		assert.match(pageProblems('x', head(`X ${word}`, 'x')).join(), /valor quebrado/);
	}
	assert.deepEqual(pageProblems('x', `${head('X', 'x')}<script>const a = null;</script><p>Fernanda, nulla</p>`), []);
});

test('title ou description repetidos e perfil sem link falham', () => {
	const link = (slug) => `<a href="/vereadores/${slug}">N</a>`;
	const pages = new Map([
		['vereadores', link('a') + link('b')],
		['vereadores/a', profile({ title: 'Mesmo' })],
		['vereadores/b', profile({ title: 'Mesmo', slug: 'b' })]
	]);
	assert.equal(siteProblems(pages).length, 2);
	pages.set('vereadores/b', profile({ title: 'Outro', slug: 'b' }));
	assert.deepEqual(siteProblems(pages), []);
	pages.set('vereadores', link('a') + '<a class="hidden" aria-hidden="true" href="/vereadores/b"></a>');
	assert.match(siteProblems(pages).join(), /falta o link para \/vereadores\/b/);
});

// HTML quebrado de propósito: cada caso precisa ser reprovado.
const [first, ...rest] = PROFILE_TABLES;
const withTable = (html) => pageProblems('vereadores/a', profile({ tables: html + rest.map((name) => table(name)).join('') })).join();
const withText = (html) => pageProblems('vereadores/a', profile() + html).join();
const BROKEN = {
	'tabela só com cabeçalho': () => withTable(table(first, '')),
	'tabela só com cabeçalho, sem tbody': () => withTable(table(first).replace(/<tbody>.*<\/tbody>/, '')),
	'tabela só com cabeçalho, fora do CsTable': () => withText('<table><thead><tr><th scope="col">N</th></tr></thead></table>'),
	'todas as células vazias': () => withTable(table(first, '<tr><th scope="row"></th><td></td></tr>')),
	'uma linha boa e outra de células vazias': () => withTable(table(first, '<tr><th scope="row">A</th><td>1</td></tr><tr><th scope="row"></th><td></td></tr>')),
	'uma célula vazia em linha boa': () => withTable(table(first, '<tr><th scope="row">A</th><td><!-- --></td></tr>')),
	'células só com &nbsp;': () => withTable(table(first, '<tr><th scope="row">&nbsp;</th><td>&nbsp;</td></tr>')),
	'tabela dentro de comentário': () => withTable(`<!-- ${table(first)} -->`),
	'"Loading..." em texto oculto': () => withText('<span class="sr-only">Loading...</span>'),
	'"Loading…" com reticências': () => withText('<p>Loading&hellip;</p>'),
	'gráfico sem legenda': () => withText('<div class="chart-container mt-2"></div>'),
	'legenda para tabela que não existe': () => withText('<div class="chart-container"></div><a href="#tabela-x" data-chart-table="x">tabela</a>'),
	'resumo ausente': () => pageProblems('vereadores/a', profile({ text: '' })).join(),
	'resumo vazio': () => pageProblems('vereadores/a', profile({ text: '<p data-profile-summary></p>' })).join(),
	'resumo dentro de comentário': () => pageProblems('vereadores/a', profile({ text: `<!-- ${summary} -->` })).join(),
	'resumo longe do nome': () => pageProblems('vereadores/a', profile({ text: `<h2>Outra seção</h2>${summary}` })).join(),
	'NaN em dinheiro': () => withText('<p>R$NaN.00</p>'),
	'NaN com símbolo': () => withText('<p>NaN%</p>'),
	'NaN escrito com entidade': () => withText('<p>&#78;aN sessões</p>'),
	'NaN partido entre elementos': () => withText('<p><b>Na</b><span>N</span></p>'),
	'Invalid Date': () => withText('<p>Coletado em Invalid Date</p>'),
	'Infinity': () => withText('<p>Infinity%</p>'),
	'Infinity formatado (∞)': () => withText('<p>R$ ∞</p>'),
	'[object Object]': () => withText('<p>[object Object]</p>'),
	'tabela oculta com hidden': () => withTable(`<div hidden>${table(first)}</div>`),
	'tabela oculta com aria-hidden': () => withTable(table(first).replace('<table', '<table aria-hidden="true"')),
	'tabela oculta com style': () => withTable(`<div style="color: red; display:none">${table(first)}</div>`),
	'tabela oculta com sr-only': () => withTable(`<div class="x sr-only">${table(first)}</div>`),
	'nome do H1 diferente do resumo': () => pageProblems('vereadores/a', profile().replace('<h1>Fulana</h1>', '<h1>Beltrana</h1>')).join(),
	'H1 vazio': () => pageProblems('vereadores/a', profile().replace('<h1>Fulana</h1>', '<h1></h1>')).join(),
	'coluna só com travessão': () => withTable(table(first, '<tr><th scope="row">A</th><td>—</td></tr><tr><th scope="row">B</th><td> — </td></tr>')),
	'menos linhas que a consulta': () => withTable(table(first, undefined, 2)),
	'mais linhas que a consulta': () => withTable(table(first, undefined, 0)),
	'número de linhas da consulta ausente': () => withTable(table(first).replace(/ data-rows="\d+"/, '')),
	'title repetido': () => repeated('<title>Mesmo</title>', '<title>Mesmo</title>'),
	'title repetido com atributo e espaços': () => repeated('<title>Mesmo</title>', '<title data-x="1"> Mesmo\n</title>'),
	'title repetido com entidade': () => repeated('<title>João</title>', '<title>Jo&atilde;o</title>')
};
function repeated(a, b) {
	const page = (title, slug) => profile({ title: 'X', slug }).replace('<title>X</title>', title).replace('content="X"', `content="${slug}"`);
	return siteProblems(new Map([['vereadores', '<a href="/vereadores/a">A</a><a href="/vereadores/b">B</a>'], ['vereadores/a', page(a, 'a')], ['vereadores/b', page(b, 'b')]])).join();
}
const REASON = [
	[/tabela só|todas as células|&nbsp;/, /sem linhas de dados/],
	[/célula/, /célula vazia/],
	[/oculta/, /escondida/],
	[/H1/, /resumo sem o nome/],
	[/travessão/, /coluna "V" só com travessão/],
	[/consulta/, /e a consulta tem/],
	[/Invalid|Infinity|object/, /valor quebrado/],
	[/tabela dentro/, /ausente/],
	[/Loading/, /"Loading\.\.\." no texto/],
	[/legenda/, /legenda/],
	[/resumo/, /sem o resumo/],
	[/NaN/, /valor quebrado/],
	[/title/, /title igual/]
];
for (const [name, run] of Object.entries(BROKEN)) {
	const reason = REASON.find(([pattern]) => pattern.test(name))[1];
	test(`reprova: ${name}`, () => {
		const problems = run();
		assert.match(problems, reason);
		assert.equal(problems.split(',tabela "').length, 1, `só o defeito do caso: ${problems}`);
	});
}

test('trocas_partido é obrigatória em /partidos', () => {
	const page = (tables) => pageProblems('partidos', head('P', 'partidos') + tables).join();
	assert.match(page(table('resumo_partidos')), /"trocas_partido" ausente/);
	assert.equal(page(table('resumo_partidos') + table('trocas_partido')), '');
});

test('não reprova tabela em <details> fechado nem coluna com travessão em parte das linhas', () => {
	assert.equal(withTable(`<details><summary>Tabela</summary>${table(first)}</details>`), '');
	assert.equal(withTable(table(first, '<tr><th scope="row">A</th><td>—</td></tr><tr><th scope="row">B</th><td>2</td></tr>')), '');
});

test('não reprova texto que só existe em atributo ou script', () => {
	assert.equal(withText('<p title="a > NaN">ok</p><script>const x = "<p>NaN</p>";</script>'), '');
});
