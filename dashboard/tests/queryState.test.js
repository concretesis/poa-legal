import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fill, hasFailed, isReady, loadedRows } from '../components/queryState.js';

// Consulta como a do Evidence: uma lista com dataLoaded e error. A que falhou também
// tem dataLoaded verdadeiro, com zero linhas.
const query = (rows, state) => Object.assign([...rows], { dataLoaded: true, error: undefined, ...state });

test('consulta pronta: carregada e sem erro, com ou sem linhas', () => {
	assert.equal(isReady(query([{ a: 1 }])), true);
	assert.equal(isReady(query([])), true);
	assert.equal(isReady([{ a: 1 }]), true);
});

test('consulta que falhou, carrega ou não existe não está pronta', () => {
	assert.equal(isReady(query([], { error: new Error('x') })), false);
	assert.equal(isReady(query([], { dataLoaded: false })), false);
	assert.equal(isReady(undefined), false);
});

test('só o erro conta como falha: carregar não mostra o aviso', () => {
	assert.equal(hasFailed(query([], { error: new Error('x') })), true);
	assert.equal(hasFailed(query([], { dataLoaded: false })), false);
	assert.equal(hasFailed(query([])), false);
	assert.equal(hasFailed(undefined), false);
});

test('fill só devolve o trecho inteiro', () => {
	assert.equal(fill`, de ${'01/2025'} a ${'11/2026'}`, ', de 01/2025 a 11/2026');
	assert.equal(fill`${0} votações`, '0 votações');
	for (const missing of [undefined, null, '', NaN]) assert.equal(fill`, de ${'01/2025'} a ${missing}`, '');
});

test('loadedRows lê a primeira linha, para a consulta carregar, e só devolve linhas prontas', () => {
	const rows = Object.assign([{ a: 1 }], { dataLoaded: true });
	assert.deepEqual(loadedRows(rows), [{ a: 1 }]);
	assert.deepEqual(loadedRows(Object.assign([{ a: null }], { dataLoaded: false })), []);
	assert.deepEqual(loadedRows(Object.assign([], { dataLoaded: true, error: new Error('x') })), []);
	assert.deepEqual(loadedRows(undefined), []);
	let read = false;
	loadedRows(new Proxy([], { get: (list, key) => (key === '0' && (read = true), list[key]) }));
	assert.equal(read, true);
});
