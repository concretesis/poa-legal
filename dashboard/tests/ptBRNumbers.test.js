import assert from 'node:assert/strict';
import { test } from 'node:test';

// O fuso precisa valer antes de o ssf carregar: ele guarda a data-base na importação.
process.env.TZ = 'America/Sao_Paulo';
const { default: ssf } = await import('ssf');
const { axisBRL, installPtBRNumbers } = await import('../components/ptBRNumbers.js');
installPtBRNumbers(ssf);

test('o mês do gráfico não recua no fuso de Porto Alegre', () => {
	assert.equal(ssf.format('mm/yyyy', new Date('2025-01-01T00:00:00')), '01/2025');
	assert.equal(ssf.format('mm/yyyy', new Date('2026-03-01T00:00:00')), '03/2026');
	assert.equal(ssf.format('dd/mm/yyyy hh:mm:ss', new Date('2025-05-01T13:45:10')), '01/05/2025 13:45:10');
});

test('números continuam no padrão brasileiro', () => {
	assert.equal(ssf.format('"R$"#,##0.00', 12744.98), 'R$ 12.744,98');
});

test('o eixo em reais não arredonda para milhares nem repete rótulo', () => {
	assert.deepEqual([0, 500, 1000, 1500].map(axisBRL), ['R$ 0', 'R$ 500', 'R$ 1.000', 'R$ 1.500']);
	assert.equal(axisBRL(0.5), 'R$ 0,50');
	assert.equal(axisBRL(-20), '-R$ 20');
});
