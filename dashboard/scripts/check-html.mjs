// Verificação do HTML gerado, no fim do "npm run build": lê os arquivos como um robô sem
// JavaScript e interrompe o build se algum dado não estiver no HTML.
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from 'parse5';

// Tabelas (atributo "name" do CsTable) que precisam ter linhas em cada página.
export const REQUIRED_TABLES = {
	'': ['faltas_tabela', 'relatorios_efetividade', 'proposicoes_tipo_tabela', 'gastos_mensais_tabela', 'top10_gastos_ano'],
	vereadores: ['lista_vereadores', 'km_vereador'],
	partidos: ['resumo_partidos', 'trocas_partido'],
	votacoes: ['votacoes_mes_tabela', 'lista_votacoes', 'votos_vereadores', 'mais_divididas'],
	sobre: ['coleta_por_fonte']
};

// Tabelas de cada perfil: com linhas ou com o aviso de que não há registro.
export const PROFILE_TABLES = [
	'historico_partidos',
	'faltas_mensal_tabela',
	'registros_efetividade',
	'proposicoes_por_tipo',
	'gastos_por_categoria',
	'gastos_evolucao_mensal',
	'km_mensal',
	'ultimas_proposicoes'
];

// Leitura com um parser de HTML (parse5), como a de um navegador: resolve entidades,
// comentários e atributos, que expressões regulares deixavam passar.
const GARBAGE = /.{0,30}(?:\b(?:undefined|NaN|null|Infinity|Invalid Date)\b|∞|\[object \w+\]).{0,30}/;
const INLINE = new Set(['a', 'abbr', 'b', 'button', 'code', 'em', 'i', 'small', 'span', 'strong', 'sub', 'sup']);
const INVISIBLE = new Set(['script', 'style', 'noscript', 'template', 'head']);
const attr = (node, name) => node.attrs?.find((item) => item.name === name)?.value;
const has = (node, name) => attr(node, name) !== undefined;

function* walk(node) {
	for (const child of node.childNodes ?? []) {
		yield child;
		yield* walk(child);
	}
}
const all = (node, ...tags) => [...walk(node)].filter((child) => tags.includes(child.tagName));

function pieces(node) {
	if (node.nodeName === '#text') return [node.value];
	if (INVISIBLE.has(node.tagName)) return [];
	const inside = (node.childNodes ?? []).flatMap(pieces);
	return INLINE.has(node.tagName) ? inside : [' ', ...inside, ' '];
}
const clean = (text) => text.replace(/\s+/g, ' ').trim();
const textOf = (node) => clean(pieces(node).join(' '));

const metaOf = (doc) => {
	const nodes = [...walk(doc)];
	const title = nodes.find((node) => node.tagName === 'title');
	return {
		title: clean((title?.childNodes ?? []).map((node) => node.value ?? '').join('')),
		description: clean(attr(nodes.find((node) => node.tagName === 'meta' && attr(node, 'name') === 'description') ?? {}, 'content') ?? ''),
		canonical: attr(nodes.find((node) => node.tagName === 'link' && attr(node, 'rel') === 'canonical') ?? {}, 'href') ?? ''
	};
};

// Escondida por atributo, estilo ou classe, nela ou em quem a contém. <details> fechado não conta:
// o conteúdo está na página e abre com um clique, também sem JavaScript.
const isHidden = (node) => {
	for (let item = node; item?.tagName; item = item.parentNode) {
		if (has(item, 'hidden') || attr(item, 'aria-hidden') === 'true') return true;
		if (/(?:display\s*:\s*none|visibility\s*:\s*hidden)/i.test(attr(item, 'style') ?? '')) return true;
		if (/(?:^|\s)(?:hidden|invisible|sr-only)(?:\s|$)/.test(attr(item, 'class') ?? '')) return true;
	}
	return false;
};

const cellsOf = (row) => row.childNodes.filter((node) => node.tagName === 'td' || node.tagName === 'th');
const isFilled = (cell) => textOf(cell) !== '' || all(cell, 'img').length > 0;

function tableProblems(table) {
	const name = attr(table, 'data-table');
	const label = name ? `tabela "${name}"` : 'tabela sem nome';
	const rows = all(table, 'tbody').flatMap((body) => all(body, 'tr'));
	if (rows.length === 0 || !rows.some((row) => cellsOf(row).some((cell) => textOf(cell).replace(/—/g, '').trim() !== ''))) {
		return [`${label} sem linhas de dados`];
	}
	if (!name) return []; // tabela escrita em Markdown

	const problems = [];
	if (isHidden(table)) problems.push(`${label} escondida`);
	const expected = attr(table, 'data-rows');
	if (expected !== String(rows.length)) problems.push(`${label} com ${rows.length} linha(s), e a consulta tem ${expected ?? 'número desconhecido'}`);
	const headers = all(table, 'thead').flatMap((head) => all(head, 'th'));
	if (!all(table, 'caption').some((caption) => textOf(caption))) problems.push(`${label} sem <caption>`);
	if (headers.length === 0 || headers.some((header) => attr(header, 'scope') !== 'col')) problems.push(`${label} sem <th scope="col">`);
	const broken = rows.filter((row) => cellsOf(row).length !== headers.length || !cellsOf(row).every(isFilled)).length;
	if (broken > 0) problems.push(`${label} com célula vazia ou faltando em ${broken} linha(s)`);
	headers.forEach((header, index) => {
		const cells = rows.map((row) => cellsOf(row)[index]).filter(Boolean);
		if (cells.length > 0 && cells.every((cell) => textOf(cell) === '—')) problems.push(`${label} com a coluna "${textOf(header)}" só com travessão`);
	});
	return problems;
}

// O resumo vem logo depois do nome: nenhum outro título ou parágrafo entre os dois.
function summaryProblems(nodes) {
	const start = nodes.findIndex((node) => node.tagName === 'h1');
	const next = nodes.slice(start + 1).find((node) => /^(?:h[1-6]|p)$/.test(node.tagName ?? ''));
	if (start < 0 || !next || !has(next, 'data-profile-summary') || textOf(next).length < 60) return ['sem o resumo abaixo do nome'];
	const problems = [];
	const name = textOf(nodes[start]);
	if (!name || !textOf(next).includes(name)) problems.push(`resumo sem o nome do título: "${name}"`);
	if (!textOf(next).includes('Câmara Municipal de Porto Alegre')) problems.push('resumo sem a fonte');
	return problems;
}

// Todo gráfico tem uma legenda visível (ChartNote.svelte) que leva a uma tabela da página.
function chartProblems(nodes, tables) {
	const charts = nodes.filter((node) => /(?:^|\s)chart-container(?:\s|$)/.test(attr(node, 'class') ?? ''));
	const notes = nodes.filter((node) => has(node, 'data-chart-table'));
	const problems = notes
		.filter((note) => !tables.has(attr(note, 'data-chart-table')) || !nodes.some((node) => attr(node, 'id') === attr(note, 'href')?.slice(1)))
		.map((note) => `legenda de gráfico aponta para a tabela "${attr(note, 'data-chart-table')}", que não está na página`);
	if (charts.length !== notes.length) problems.push(`${charts.length} gráfico(s) e ${notes.length} legenda(s) com a tabela dos números`);
	return problems;
}

/** Problemas de uma página. `route` é o caminho sem barras nas pontas ('' na inicial). */
export function pageProblems(route, html) {
	const problems = [];
	const doc = parse(html);
	const nodes = [...walk(doc)];
	const meta = metaOf(doc);

	// Com e sem espaço entre os elementos: "<b>Na</b>N" também aparece como NaN.
	const texts = [textOf(doc), clean(pieces(doc).join('')), meta.title, meta.description];
	const garbage = texts.map((text) => text.match(GARBAGE)).find(Boolean);
	if (garbage) problems.push(`valor quebrado no texto: "${garbage[0].trim()}"`);
	if (/\bLoading\s*(?:\.\.\.|…)/i.test(texts[0])) problems.push('"Loading..." no texto');
	if (!meta.canonical.endsWith(route ? `/${route}/` : '/')) problems.push(`canonical errada: "${meta.canonical}"`);

	const found = nodes.filter((node) => node.tagName === 'table');
	const tables = new Set(found.map((table) => attr(table, 'data-table')).filter(Boolean));
	problems.push(...found.flatMap(tableProblems), ...chartProblems(nodes, tables));

	const isProfile = /^vereadores\/[^/]+$/.test(route);
	const empty = new Set(nodes.map((node) => attr(node, 'data-empty-table')).filter(Boolean));
	for (const name of isProfile ? PROFILE_TABLES : (REQUIRED_TABLES[route] ?? [])) {
		if (!tables.has(name) && !(isProfile && empty.has(name))) problems.push(`tabela "${name}" ausente`);
	}
	if (isProfile) problems.push(...summaryProblems(nodes));
	return problems;
}

/** Problemas entre páginas: títulos e descrições repetidos, e perfis sem link em /vereadores. */
export function siteProblems(pages) {
	const problems = [];
	const profiles = [...pages].filter(([route]) => /^vereadores\/[^/]+$/.test(route)).map(([route, html]) => [route, metaOf(parse(html))]);
	if (profiles.length === 0) problems.push('nenhum perfil publicado');

	for (const field of ['title', 'description']) {
		const seen = new Map();
		for (const [route, meta] of profiles) {
			const value = meta[field];
			if (!value) problems.push(`/${route}: ${field} vazio`);
			else if (seen.has(value)) problems.push(`/${route}: ${field} igual ao de /${seen.get(value)}`);
			else seen.set(value, route);
		}
	}

	const linked = new Set(
		all(parse(pages.get('vereadores') ?? ''), 'a')
			.filter((link) => attr(link, 'aria-hidden') !== 'true' && !/(?:^|\s)hidden(?:\s|$)/.test(attr(link, 'class') ?? ''))
			.map((link) => (attr(link, 'href') ?? '').replace(/[?#].*$/, '').replace(/^\/|\/$/g, ''))
	);
	for (const [route] of profiles) if (!linked.has(route)) problems.push(`/vereadores: falta o link para /${route}`);
	return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
	const buildDir = fileURLToPath(new URL('../build/', import.meta.url));
	const listed = readFileSync(join(buildDir, 'sitemap.xml'), 'utf8');
	const routes = [...listed.matchAll(/<loc>https?:\/\/[^/]+\/(.*?)\/?<\/loc>/g)].map((match) => match[1]);
	const pages = new Map(routes.map((route) => [route, readFileSync(join(buildDir, route, 'index.html'), 'utf8')]));

	// Um perfil fora do sitemap escaparia da verificação.
	const folders = readdirSync(join(buildDir, 'vereadores'), { withFileTypes: true }).filter((entry) => entry.isDirectory());
	const problems = [
		...folders.filter((entry) => !pages.has(`vereadores/${entry.name}`)).map((entry) => `/vereadores/${entry.name}: fora do sitemap`),
		...[...pages].flatMap(([route, html]) => pageProblems(route, html).map((problem) => `/${route}: ${problem}`)),
		...siteProblems(pages)
	];
	if (problems.length > 0) {
		console.error(`check-html: ${problems.length} problema(s) no HTML gerado`);
		for (const problem of problems) console.error(`  ${problem}`);
		process.exit(1);
	}
	console.log(`check-html: ${pages.size} páginas conferidas, ${folders.length} perfis com resumo e link`);
}
