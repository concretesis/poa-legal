import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildErrorReport } from '../components/errorReport.js';
import { CONTACT_EMAIL } from '../components/site.js';

test('o aviso de erro vai para o contato do site, com o endereço da página', () => {
	const url = new URL(buildErrorReport('/vereadores/jose-freitas/'));
	assert.equal(url.protocol, 'mailto:');
	assert.equal(url.pathname, CONTACT_EMAIL);
	assert.equal(url.searchParams.get('subject'), 'Erro no POA Legal');
	assert.match(url.searchParams.get('body'), /^Página: https:\/\/poalegal\.concretesis\.dev\/vereadores\/jose-freitas\/\r\n/);
});

test('o aviso de erro não leva nada do que a pessoa escolheu na página', () => {
	assert.doesNotMatch(buildErrorReport('/escreva/'), /assunto|vereador=/);
});
