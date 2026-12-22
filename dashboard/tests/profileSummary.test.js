import assert from 'node:assert/strict';
import { test } from 'node:test';
import { profileData, profileDescription, profileSummary, profileTitle } from '../components/profileSummary.js';

const full = {
	nome: 'Karen Santos', partido: 'PSOL',
	faltas: 23, sessoes_devidas: 219, sessoes_licenca: 30, sessoes_justificadas: 2,
	falt_ini: '01/2025', falt_fim: '11/2026',
	total_proposicoes: 32, prop_ano_ini: 2025, prop_ano_fim: 2026,
	total_gasto: 39564.17, gasto_ini: '01/2025', gasto_fim: '12/2026',
	coleta_ini: '17/12/2026', coleta_fim: '19/12/2026', visto_ini: 2025, visto_fim: 2026
};
const empty = {
	nome: 'José Vendruscollo', partido: null, faltas: null, sessoes_devidas: null, sessoes_licenca: null,
	sessoes_justificadas: null, falt_ini: null, falt_fim: null, total_proposicoes: null, prop_ano_ini: null,
	prop_ano_fim: null, total_gasto: null, gasto_ini: null, gasto_fim: null,
	coleta_ini: '17/12/2026', coleta_fim: '19/12/2026', visto_ini: 2026, visto_fim: 2026
};
const noGarbage = (text) => assert.doesNotMatch(text, /undefined|NaN|null|\s\s|\(\)|R\$ 0,00/);

test('perfil completo: cada dado com o seu período, licenças e justificadas separadas', () => {
	assert.equal(
		profileSummary(full),
		'Karen Santos (PSOL) faltou a 23 de 219 sessões plenárias ordinárias e extraordinárias entre 01/2025 e 11/2026, segundo dados da Câmara Municipal de Porto Alegre; outras 2 dessas sessões foram justificadas. ' +
			'A conta parte das 249 sessões do seu período de mandato e desconta 30 em que estava em licença. ' +
			'Apresentou 32 proposições (2025 a 2026), em autoria ou coautoria, e usou R$ 39.564,17 da cota mensal do gabinete (01/2025 a 12/2026). ' +
			'Dados coletados entre 17/12/2026 e 19/12/2026.'
	);
});

test('sem faltas, um só mês e singular', () => {
	const text = profileSummary({
		...full, faltas: 0, sessoes_devidas: 1, sessoes_licenca: 0, sessoes_justificadas: 0, falt_ini: '03/2025', falt_fim: '03/2025',
		total_proposicoes: 1, prop_ano_fim: 2025, total_gasto: null, gasto_ini: null, gasto_fim: null, coleta_ini: '19/12/2026'
	});
	assert.equal(
		text,
		'Karen Santos (PSOL) não teve falta registrada na única sessão plenária ordinária ou extraordinária em que exercia o mandato em 03/2025, segundo dados da Câmara Municipal de Porto Alegre. ' +
			'Apresentou 1 proposição (2025), em autoria ou coautoria. Dados coletados em 19/12/2026.'
	);
});

test('uma licença e uma justificativa concordam no singular', () => {
	const text = profileSummary({ ...full, faltas: 1, sessoes_licenca: 1, sessoes_justificadas: 1 });
	assert.match(text, /faltou a 1 de 219 sessões/);
	assert.match(text, /; outra dessas sessões foi justificada\. A conta parte das 220 sessões do seu período de mandato e desconta 1 em que estava em licença\./);
	assert.match(profileSummary({ ...full, sessoes_licenca: 0 }), /; outras 2 dessas sessões foram justificadas\./);
	assert.match(profileSummary({ ...full, sessoes_justificadas: 0 }), /Porto Alegre\. A conta parte das 249 sessões .* desconta 30 em que estava em licença\./);
	assert.match(profileSummary({ ...full, faltas: 0, sessoes_licenca: 0 }), /; 2 dessas sessões foram justificadas\./);
});

test('sem licença, a base são todas as sessões do mandato e não há desconto a explicar', () => {
	const text = profileSummary({ ...full, sessoes_licenca: 0 });
	assert.match(text, /faltou a 23 das 219 sessões plenárias ordinárias e extraordinárias em que exercia o mandato entre/);
	assert.doesNotMatch(text, /A conta parte|licença/);
});

test('com licença, o resumo não diz que o mandato durou só as sessões da conta', () => {
	assert.doesNotMatch(profileSummary(full), /exercia o mandato/);
	const single = profileSummary({ ...full, faltas: 0, sessoes_devidas: 1, sessoes_licenca: 4, sessoes_justificadas: 0 });
	assert.match(single, /não teve falta registrada na única sessão plenária ordinária ou extraordinária fora de licença entre/);
	assert.match(single, /A conta parte das 5 sessões do seu período de mandato e desconta 4 em que estava em licença\./);
});

test('só licenças no período não vira zero falta', () => {
	const text = profileSummary({ ...full, faltas: 0, sessoes_devidas: 0, sessoes_licenca: 4, sessoes_justificadas: 0 });
	assert.match(text, /^Karen Santos \(PSOL\) esteve em licença nas 4 sessões/);
	assert.doesNotMatch(text, /falta/);
});

test('sem sessões, as outras frases continuam citáveis, com nome e fonte', () => {
	const text = profileSummary({ ...full, faltas: null, sessoes_devidas: null, sessoes_licenca: null, sessoes_justificadas: null, falt_ini: null, falt_fim: null });
	assert.match(text, /^Karen Santos \(PSOL\) apresentou 32 proposições .*, segundo dados da Câmara Municipal de Porto Alegre\. Dados/);
	noGarbage(text);
});

test('só gastos', () => {
	const text = profileSummary({ ...full, total_proposicoes: null, prop_ano_ini: null, prop_ano_fim: null });
	assert.match(text, /\. Usou R\$ 39\.564,17 da cota mensal/);
});

test('gasto zero informado pela Câmara é dito como tal, não omitido', () => {
	const text = profileSummary({ ...full, total_gasto: 0 });
	assert.match(text, /, e não teve gasto lançado na cota mensal do gabinete \(01\/2025 a 12\/2026\)\./);
	noGarbage(text);
});

test('sem nenhum dado, diz que não há registros', () => {
	assert.equal(
		profileSummary(empty),
		'Não há registros de sessões, proposições ou gastos de José Vendruscollo nos dados da Câmara Municipal de Porto Alegre coletados entre 17/12/2026 e 19/12/2026.'
	);
	noGarbage(profileDescription(empty));
	noGarbage(profileTitle(empty));
});

test('título e descrição trazem nome, partido e período', () => {
	assert.equal(profileTitle(full), 'Karen Santos (PSOL): faltas, propostas e gastos, 2025 a 2026 | POA Legal');
	assert.equal(profileTitle(empty), 'José Vendruscollo: registros na Câmara de Porto Alegre, 2026 | POA Legal');
	assert.equal(
		profileDescription(full),
		'Karen Santos (PSOL), 2025 a 2026: 23 faltas em 219 sessões, 32 proposições e R$ 39.564,17 da cota mensal. Site independente, com link para a fonte oficial.'
	);
});

// Consulta como a do Evidence: uma lista com dataLoaded e error.
const query = (row, state = {}) => Object.assign(row ? [row] : [], { dataLoaded: true, error: undefined, ...state });
const info = { vereador_id: 'a', nome_parlamentar: 'Fulana', partido: 'X' };
const kpis = { vereador_id: 'a', faltas: 1, coleta_ini: '17/12/2026', coleta_fim: '19/12/2026' };

test('o resumo só tem dados com as duas consultas carregadas, sem erro, com nome e coleta', () => {
	assert.deepEqual(profileData(query(info), query(kpis)), { ...kpis, ...info, nome: 'Fulana' });
	const incomplete = {
		'identificação ausente': [undefined, query(kpis)],
		'métricas ausentes': [query(info), undefined],
		'identificação carregando': [query(info, { dataLoaded: false }), query(kpis)],
		'métricas carregando': [query(info), query(kpis, { dataLoaded: false })],
		'erro na identificação': [query(info, { error: new Error('x') }), query(kpis)],
		'erro nas métricas': [query(info), query(kpis, { error: new Error('x') })],
		'sem linhas': [query(null), query(kpis)],
		'sem nome': [query({ ...info, nome_parlamentar: null }), query(kpis)],
		'sem início da coleta': [query(info), query({ ...kpis, coleta_ini: null })],
		'sem fim da coleta': [query(info), query({ ...kpis, coleta_fim: null })],
		'métricas de outro vereador': [query(info), query({ ...kpis, vereador_id: 'b' })]
	};
	for (const [name, args] of Object.entries(incomplete)) assert.equal(profileData(...args), undefined, name);
});
