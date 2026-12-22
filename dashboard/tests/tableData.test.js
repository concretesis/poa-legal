import assert from 'node:assert/strict';
import { test } from 'node:test';
import { cellText, filterRows, sortRows, toCsv } from '../components/tableData.js';

const columns = [
	{ id: 'link', title: 'Vereador', type: 'link', label: 'nome' },
	{ id: 'faltas', title: 'Faltas', format: 'int' },
	{ id: 'fonte', title: 'Fonte', type: 'link', text: 'CMPA ↗' }
];
const rows = [
	{ link: '/vereadores/a', nome: 'Cláudia Araújo', faltas: 10, fonte: 'https://x.test/a' },
	{ link: '/vereadores/b', nome: 'Atena', faltas: 9, fonte: 'https://x.test/b' },
	{ link: '/vereadores/c', nome: 'Érico', faltas: null, fonte: null }
];

test('números, dinheiro e porcentagem saem no padrão brasileiro, com espaço comum', () => {
	assert.equal(cellText({ v: 1900.4 }, { id: 'v', format: 'int' }), '1.900');
	assert.equal(cellText({ v: 12744.98 }, { id: 'v', format: 'brl' }), 'R$ 12.744,98');
	assert.equal(cellText({ v: 0.0641 }, { id: 'v', format: 'pct1' }), '6,4%');
	assert.equal(cellText({ v: 0.785 }, { id: 'v', format: 'pct0' }), '79%');
	assert.equal(cellText({ v: 5n }, { id: 'v', format: 'int' }), '5');
});

test('zero é zero, e valor ausente vira travessão, nunca null, NaN ou zero', () => {
	assert.equal(cellText({ v: 0 }, { id: 'v', format: 'int' }), '0');
	for (const v of [null, undefined, NaN, '']) {
		assert.equal(cellText({ v }, { id: 'v', format: 'int' }), '—');
		assert.equal(cellText({ v }, { id: 'v' }), '—');
	}
});

test('a célula de link mostra o rótulo, e fica com travessão sem endereço', () => {
	assert.equal(cellText(rows[0], columns[0]), 'Cláudia Araújo');
	assert.equal(cellText(rows[0], columns[2]), 'CMPA ↗');
	assert.equal(cellText(rows[2], columns[2]), '—');
});

test('a busca ignora acentos e maiúsculas e não acha rótulos fixos', () => {
	assert.deepEqual(filterRows(rows, columns, 'claudia ARAUJO').map((r) => r.nome), ['Cláudia Araújo']);
	assert.equal(filterRows(rows, columns, 'cmpa').length, 0);
	assert.equal(filterRows(rows, columns, ' ').length, 3);
});

test('a ordem é numérica para números, pt-BR para textos, com ausentes no fim', () => {
	assert.deepEqual(sortRows(rows, columns[1], 1).map((r) => r.faltas), [9, 10, null]);
	assert.deepEqual(sortRows(rows, columns[1], -1).map((r) => r.faltas), [10, 9, null]);
	assert.deepEqual(sortRows(rows, columns[0], 1).map((r) => r.nome), ['Atena', 'Cláudia Araújo', 'Érico']);
	assert.equal(rows[0].faltas, 10, 'não altera a lista original');
});

test('sortBy ordena pela coluna de origem, como datas escritas em dd/mm/aaaa', () => {
	const dated = [{ d: '01/12/2026', iso: '2026-12-01' }, { d: '15/02/2026', iso: '2026-02-15' }];
	assert.deepEqual(sortRows(dated, { id: 'd', sortBy: 'iso' }, 1).map((r) => r.d), ['15/02/2026', '01/12/2026']);
});

test('o CSV traz valores sem formatação, com aspas escapadas', () => {
	const csv = toCsv([{ link: '/v/a', nome: 'A "B"', faltas: 3, fonte: 'https://x.test' }], columns);
	assert.equal(csv, '"Vereador","Faltas","Fonte"\r\n"A ""B""","3","https://x.test"');
});

test('valor ausente usa o texto da coluna, na tabela, na busca e no CSV; zero continua zero', () => {
	const column = { id: 'v', title: 'Gasto', format: 'brl', empty: 'Sem registro' };
	assert.equal(cellText({ v: null }, column), 'Sem registro');
	assert.equal(cellText({ v: 0 }, column), 'R$ 0,00');
	assert.equal(filterRows([{ v: null }, { v: 0 }], [column], 'sem registro').length, 1);
	assert.equal(toCsv([{ v: null }, { v: 0 }], [column]), '"Gasto"\r\n"Sem registro"\r\n"0"');
	assert.deepEqual(sortRows([{ v: null }, { v: 5 }, { v: 0 }], column, 1).map((r) => r.v), [0, 5, null]);
	assert.deepEqual(sortRows([{ v: null }, { v: 5 }, { v: 0 }], column, -1).map((r) => r.v), [5, 0, null]);
});

test('o CSV não leva sobra de ponto flutuante', () => {
	const csv = toCsv([{ v: 20974.660000000003, p: 0.02564102564102564 }], [{ id: 'v', title: 'V', format: 'brl' }, { id: 'p', title: 'P', format: 'pct1' }]);
	assert.equal(csv.split('\r\n')[1], '"20974.66","0.0256"');
});
