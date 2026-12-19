// Modelos de e-mail para a Câmara e os gabinetes. Funções puras: nada aqui envia
// mensagem nem guarda o que a pessoa escreve.

export const CHANNELS = {
	chamber: {
		name: 'Câmara Municipal (e-mail geral)',
		email: 'camara@camarapoa.rs.gov.br',
		source: 'https://www.camarapoa.rs.gov.br/institucional/contato'
	},
	ombudsman: {
		name: 'Ouvidoria da Câmara',
		email: 'ouvidoria@camarapoa.rs.gov.br',
		source: 'https://transparencia.camarapoa.rs.gov.br/ouvidoria'
	}
};

export const TOPICS = [
	{ id: 'bairro', label: 'Problema no bairro' },
	{ id: 'proposicao', label: 'Proposta de um vereador' },
	{ id: 'votacao', label: 'Voto em uma votação' },
	{ id: 'faltas', label: 'Faltas nas sessões' },
	{ id: 'gastos', label: 'Gastos e quilometragem' },
	{ id: 'reclamacao', label: 'Reclamação ou denúncia' }
];

export const STANCES = [
	{ id: 'apoiar', label: 'Apoiar' },
	{ id: 'criticar', label: 'Criticar' },
	{ id: 'sugerir', label: 'Sugerir mudança' }
];

const ABSENCES_SOURCE = 'https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade';
const OFFICIAL_EMAIL = /^[A-Za-z0-9._-]+@camarapoa\.rs\.gov\.br$/;
const CAST_VOTES = new Set(['sim', 'nao', 'abstencao']);
const SUMMARY_LIMIT = 220;

const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
const integer = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });

function shorten(text) {
	const clean = (text ?? '').replace(/^[\s\-–]+/, '').trim();
	return clean.length > SUMMARY_LIMIT ? `${clean.slice(0, SUMMARY_LIMIT).trimEnd()}…` : clean;
}

/** Destinatário do assunto, ou null quando ainda falta escolher o vereador. */
export function resolveRecipient({ topic, office = null }) {
	if (topic === 'reclamacao') return { ...pick(CHANNELS.ombudsman), viaChamber: false };
	if (!office) {
		return topic === 'bairro' ? { ...pick(CHANNELS.chamber), viaChamber: false } : null;
	}
	const direct = OFFICIAL_EMAIL.test(office.email ?? '');
	return {
		name: `Gabinete de ${office.name}`,
		email: direct ? office.email : CHANNELS.chamber.email,
		viaChamber: !direct
	};
}

function pick({ name, email }) {
	return { name, email };
}

const templates = {
	bairro: ({ office }) => ({
		subject: 'Problema no bairro [nome do bairro]',
		paragraphs: [
			'Quero relatar um problema no bairro [nome do bairro]: [descreva o que está acontecendo].',
			'Local: [rua, número ou ponto de referência]\nDesde quando: [data aproximada]',
			`Peço que ${office ? 'o gabinete' : 'a Câmara'} acompanhe o caso e responda o que pode ser feito.`
		]
	}),

	proposicao: ({ bill, stance }) => {
		const title = bill?.title ?? '[número da proposta]';
		const variants = {
			apoiar: {
				subject: `Apoio à proposta ${title}`,
				text: `Apoio a proposta ${title} porque [explique o motivo].`
			},
			criticar: {
				subject: `Crítica à proposta ${title}`,
				text: `Discordo da proposta ${title} porque [explique o motivo]. Peço que o gabinete considere esse ponto.`
			},
			sugerir: {
				subject: `Sugestão para a proposta ${title}`,
				text: `Tenho uma sugestão para a proposta ${title}: [descreva a mudança]. Ela ajudaria porque [explique o motivo].`
			}
		};
		const { subject, text } = variants[stance] ?? variants.apoiar;
		return {
			subject,
			paragraphs: [text, bill?.summary ? `Ementa: ${shorten(bill.summary)}` : ''],
			source: bill?.source
		};
	},

	votacao: ({ office, vote }) => {
		if (!vote) {
			return {
				subject: 'Pergunta sobre uma votação',
				paragraphs: ['Qual foi o motivo do voto na votação de [data] sobre [projeto]?']
			};
		}
		const cast = CAST_VOTES.has(vote.choice);
		const record = cast ? `o voto "${vote.label}" de ${office.name}` : `"${vote.label}" para ${office.name}`;
		return {
			subject: `Pergunta sobre a votação de ${vote.title}`,
			paragraphs: [
				`Na votação de ${vote.date} sobre ${vote.title}, o portal da Câmara registra ${record}. ${
					cast ? 'Qual foi o motivo desse voto?' : 'Por que não houve voto nessa votação?'
				}`
			],
			source: vote.source
		};
	},

	faltas: ({ absences }) => {
		const subject = 'Pergunta sobre faltas nas sessões';
		if (!(absences?.count > 0)) {
			return {
				subject,
				paragraphs: ['Como o gabinete informa a população quando há ausência ou licença nas sessões?'],
				source: ABSENCES_SOURCE
			};
		}
		const { count, sessions, period } = absences;
		return {
			subject,
			paragraphs: [
				`Os relatórios de efetividade da Câmara registram ${integer.format(count)} ${
					count === 1 ? 'falta' : 'faltas'
				} em ${integer.format(sessions)} sessões, de ${period}. Qual foi o motivo ${
					count === 1 ? 'dessa ausência' : 'dessas ausências'
				}?`
			],
			source: ABSENCES_SOURCE
		};
	},

	gastos: ({ expense }) => {
		if (!expense) {
			return {
				subject: 'Pergunta sobre os gastos do gabinete',
				paragraphs: ['Em quais atividades do mandato o gabinete usou a verba em [mês e ano]?']
			};
		}
		const amount = brl.format(expense.amount);
		if (expense.km) {
			return {
				subject: 'Pergunta sobre a indenização por uso de veículo',
				paragraphs: [
					`Vi nos dados públicos da Câmara que o gabinete recebeu indenização por ${integer.format(
						expense.km
					)} km em ${expense.month}, no valor de ${amount}. Quais deslocamentos do mandato somaram essa quilometragem?`
				],
				source: expense.source
			};
		}
		return {
			subject: `Pergunta sobre gastos com ${expense.category}`,
			paragraphs: [
				`Vi nos dados públicos da Câmara que o gabinete gastou ${amount} em ${expense.category} em ${expense.month}. Em quais atividades do mandato esse valor foi usado?`
			],
			source: expense.source
		};
	},

	reclamacao: () => ({
		subject: 'Reclamação ou denúncia',
		paragraphs: [
			'Quero registrar uma [reclamação ou denúncia].',
			'O que aconteceu: [descreva o fato]\nQuando e onde: [data e local]\nPessoas ou setores envolvidos: [se souber]\nDocumentos ou links: [se tiver]',
			'Peço a confirmação do recebimento e o prazo de resposta.'
		]
	})
};

/** Assunto e corpo do e-mail, ou null quando ainda falta escolher o vereador. */
export function buildEmail(context) {
	const { topic, office = null } = context;
	const recipient = resolveRecipient({ topic, office });
	if (!recipient || !templates[topic]) return null;

	const { subject, paragraphs, source } = templates[topic](context);
	const greeting =
		topic === 'reclamacao'
			? 'Olá, equipe da Ouvidoria.'
			: office
				? `Olá, gabinete de ${office.name}.`
				: 'Olá, equipe da Câmara.';

	return {
		subject: recipient.viaChamber ? `Para o gabinete de ${office.name}: ${subject}` : subject,
		body: [greeting, ...paragraphs, source ? `Fonte: ${source}` : '', '[seu nome]\n[seu bairro]']
			.filter(Boolean)
			.join('\n\n')
	};
}

/** Link mailto com as quebras de linha que os programas de e-mail esperam (RFC 6068). */
export function buildMailto({ to, subject, body }) {
	const text = encodeURIComponent(body.replace(/\r?\n/g, '\r\n'));
	return `mailto:${to}?subject=${encodeURIComponent(subject)}&body=${text}`;
}

/** Ainda há trecho entre colchetes para a pessoa preencher? */
export function hasPlaceholders(text) {
	return /\[[^\]\n]+\]/.test(text ?? '');
}

/** Endereço da página "Escreva para a Câmara" já no contexto pedido. */
export function writeUrl(params) {
	const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value));
	return `/escreva?${query}`;
}
