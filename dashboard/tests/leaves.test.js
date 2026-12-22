import assert from 'node:assert/strict';
import { test } from 'node:test';
import { hasOpenLeave, leaveLabel, leaveReports, leavesSentence } from '../components/leaves.js';
import { profileSummary } from '../components/profileSummary.js';

const leave = {
	tipo: 'licenca_cargo_publico', inicio: '30/01/2026', fim: '16/11/2026', cargo: 'Secretário Municipal de Exemplo',
	relatorio_inicio: '02/2026', url_inicio: 'https://exemplo.test/02.pdf', relatorio_fim: '11/2026', url_fim: 'https://exemplo.test/11.pdf'
};
const open = { ...leave, inicio: '18/11/2026', fim: null, cargo: null, relatorio_inicio: '11/2026', url_inicio: leave.url_fim, relatorio_fim: null, url_fim: null };
const ended = { ...open, tipo: 'mandato_encerrado', inicio: '30/12/2025' };
const note = { ...open, tipo: 'nota_relatorio', inicio: '30/11/2026', fim: '30/11/2026' };

test('cada tipo tem o seu texto, e o cargo só aparece quando a nota informa', () => {
	assert.equal(leaveLabel(leave), 'Licença para cargo público de 30/01/2026 a 16/11/2026 (Secretário Municipal de Exemplo)');
	assert.equal(leaveLabel(open), 'Licença para cargo público a partir de 18/11/2026');
	assert.equal(leaveLabel(ended), 'Mandato encerrado em 30/12/2025');
});

test('a nota sem resumo não diz o assunto nem a data do fato', () => {
	assert.equal(leaveLabel(note), 'Há uma nota da Câmara sobre este mandato');
	assert.equal(leavesSentence([note]), '');
});

test('fontes: um link por relatório, sem repetir', () => {
	assert.deepEqual(leaveReports(leave), [{ month: '02/2026', url: leave.url_inicio }, { month: '11/2026', url: leave.url_fim }]);
	assert.deepEqual(leaveReports(open), [{ month: '11/2026', url: leave.url_fim }]);
	assert.equal(leaveReports({ ...leave, url_fim: leave.url_inicio }).length, 1);
});

test('só a licença sem data de fim conta como aberta', () => {
	assert.equal(hasOpenLeave([leave, ended, note]), false);
	assert.equal(hasOpenLeave([leave, open]), true);
});

test('frase do resumo junta os períodos e não inventa retorno', () => {
	assert.equal(leavesSentence([]), '');
	assert.equal(leavesSentence([leave]), 'Esteve em licença para exercer cargo público de 30/01/2026 a 16/11/2026.');
	assert.equal(leavesSentence([leave, open]), 'Esteve em licença para exercer cargo público de 30/01/2026 a 16/11/2026 e a partir de 18/11/2026.');
	assert.equal(leavesSentence([open]), 'Entrou em licença para exercer cargo público a partir de 18/11/2026.');
	assert.equal(leavesSentence([leave, leave, ended]), 'Esteve em licença para exercer cargo público de 30/01/2026 a 16/11/2026 e de 30/01/2026 a 16/11/2026. O mandato foi encerrado em 30/12/2025.');
});

test('a frase entra no resumo antes da data da coleta', () => {
	const data = {
		nome: 'Fulana', partido: 'X', faltas: 1, sessoes_devidas: 9, sessoes_licenca: 0, sessoes_justificadas: 0,
		falt_ini: '01/2025', falt_fim: '12/2025', coleta_ini: '17/12/2026', coleta_fim: '19/12/2026'
	};
	assert.match(profileSummary(data, [leave]), /Alegre\. Esteve em licença .* 16\/11\/2026\. Dados coletados entre/);
	assert.equal(profileSummary(data, []), profileSummary(data));
	assert.match(profileSummary({ ...data, sessoes_devidas: null, faltas: null }, [leave]), /^Não há registros .*\. Esteve em licença/);
});
