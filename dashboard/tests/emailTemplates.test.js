import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
	CHANNELS,
	buildEmail,
	buildMailto,
	hasPlaceholders,
	resolveRecipient,
	writeUrl
} from '../components/emailTemplates.js';

// Pessoas e números fictícios.
const office = { id: 'fulana-teste', name: 'Fulana Teste', email: 'fulana@camarapoa.rs.gov.br' };

test('gabinete com e-mail publicado recebe direto', () => {
	assert.deepEqual(resolveRecipient({ topic: 'faltas', office }), {
		name: 'Gabinete de Fulana Teste',
		email: 'fulana@camarapoa.rs.gov.br',
		viaChamber: false
	});
});

test('gabinete sem e-mail, ou com endereço de fora da Câmara, vai pelo e-mail geral', () => {
	for (const email of [null, '', 'fulana@example.com', 'a@camarapoa.rs.gov.br,b@example.com']) {
		const recipient = resolveRecipient({ topic: 'faltas', office: { ...office, email } });
		assert.equal(recipient.email, CHANNELS.chamber.email);
		assert.equal(recipient.viaChamber, true);
	}
	const { subject } = buildEmail({ topic: 'bairro', office: { ...office, email: null } });
	assert.match(subject, /^Para o gabinete de Fulana Teste: /);
});

test('reclamação vai sempre para a Ouvidoria', () => {
	assert.equal(resolveRecipient({ topic: 'reclamacao', office }).email, CHANNELS.ombudsman.email);
});

test('assunto de gabinete sem vereador escolhido não tem destinatário', () => {
	assert.equal(resolveRecipient({ topic: 'votacao', office: null }), null);
	assert.equal(buildEmail({ topic: 'votacao', office: null }), null);
	assert.equal(resolveRecipient({ topic: 'bairro', office: null }).email, CHANNELS.chamber.email);
});

test('faltas: cita número, período e fonte, no singular e no plural', () => {
	const absences = { count: 3, sessions: 100, period: 'fevereiro a novembro de 2026' };
	const many = buildEmail({ topic: 'faltas', office, absences }).body;
	assert.match(many, /registram 3 faltas em 100 sessões, de fevereiro a novembro de 2026/);
	assert.match(many, /Fonte: https:\/\//);
	const one = buildEmail({ topic: 'faltas', office, absences: { ...absences, count: 1 } }).body;
	assert.match(one, /registram 1 falta em 100 sessões/);
	assert.match(one, /motivo dessa ausência\?/);
});

test('faltas: sem falta registrada, o texto não afirma que houve', () => {
	for (const absences of [null, { count: 0, sessions: 100, period: 'x' }]) {
		assert.doesNotMatch(buildEmail({ topic: 'faltas', office, absences }).body, /registram \d/);
	}
});

test('gastos: quilometragem pergunta pelos deslocamentos; outra categoria, pelo uso', () => {
	const expense = { category: 'Veículo', month: '11/2026', amount: 3770.55, km: 1900, source: 'https://x.test/1' };
	const km = buildEmail({ topic: 'gastos', office, expense }).body.replace(/\u00a0/g, ' ');
	assert.match(km, /indenização por 1\.900 km em 11\/2026, no valor de R\$ 3\.770,55/);
	assert.match(km, /Fonte: https:\/\/x\.test\/1/);
	const other = buildEmail({ topic: 'gastos', office, expense: { ...expense, category: 'Correios', km: null } });
	assert.match(other.body, /em Correios em 11\/2026/);
	assert.doesNotMatch(other.body, /km/);
});

test('proposição: o texto muda com a posição e corta ementa longa', () => {
	const bill = { title: 'PLL 1/2026', summary: 'A'.repeat(400), source: 'https://x.test/2' };
	const texts = ['apoiar', 'criticar', 'sugerir'].map(
		(stance) => buildEmail({ topic: 'proposicao', office, bill, stance }).body
	);
	assert.equal(new Set(texts).size, 3);
	assert.ok(texts.every((t) => t.includes('PLL 1/2026') && !t.includes('A'.repeat(300))));
});

test('proposição: ementa não começa com traço solto do número do processo', () => {
	const bill = { title: 'PLL 1/2026', summary: ' - INCLUI DATA', source: 'https://x.test/2' };
	assert.match(buildEmail({ topic: 'proposicao', office, bill, stance: 'apoiar' }).body, /Ementa: INCLUI DATA/);
});

test('votação: separa voto dado de voto não registrado', () => {
	const vote = { title: 'PLL 2/26', date: '09/09/2026', choice: 'sim', label: 'Sim', source: 'https://x.test/3' };
	assert.match(buildEmail({ topic: 'votacao', office, vote }).body, /voto "Sim".*motivo desse voto\?/s);
	const absent = buildEmail({ topic: 'votacao', office, vote: { ...vote, choice: 'ausente', label: 'Ausente' } });
	assert.match(absent.body, /"Ausente"/);
	assert.doesNotMatch(absent.body, /desse voto/);
});

test('mailto: escapa acentos, & e quebras de linha', () => {
	const href = buildMailto({ to: office.email, subject: 'Olá & tchau', body: 'linha 1\nação? #2' });
	assert.equal(
		href,
		'mailto:fulana@camarapoa.rs.gov.br?subject=Ol%C3%A1%20%26%20tchau&body=linha%201%0D%0Aa%C3%A7%C3%A3o%3F%20%232'
	);
});

test('lacunas: todo modelo novo pede nome e bairro, texto completo não acusa', () => {
	assert.equal(hasPlaceholders(buildEmail({ topic: 'reclamacao' }).body), true);
	assert.equal(hasPlaceholders('Olá. Fulana, Centro'), false);
});

test('link de contexto só leva os campos preenchidos', () => {
	assert.equal(writeUrl({ assunto: 'faltas', vereador: 'fulana-teste', votacao: null }), '/escreva?assunto=faltas&vereador=fulana-teste');
});
