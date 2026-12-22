// Resumo, título e descrição de cada perfil, montados a partir das métricas da página
// (consulta "vereador_kpis"). Sem dado, a frase não aparece: ausência não vira zero.
import { leavesSentence } from './leaves.js';
import { isReady } from './queryState.js';
import { formatNumber } from './tableData.js';

const CMPA = 'segundo dados da Câmara Municipal de Porto Alegre';

// Uma consulta só vale depois de carregada, sem erro e com linha.
const firstRow = (query) => {
	const row = query?.[0]; // ler a linha é o que faz o Evidence buscar os dados
	return row && isReady(query) ? row : undefined;
};

/** Junta identificação e métricas do mesmo vereador; indefinido enquanto faltar algo. */
export function profileData(infoQuery, kpisQuery) {
	const [info, kpis] = [firstRow(infoQuery), firstRow(kpisQuery)];
	if (!info?.nome_parlamentar || !kpis?.coleta_ini || !kpis.coleta_fim) return undefined;
	if (info.vereador_id !== kpis.vereador_id) return undefined; // troca de perfil pela metade
	return { ...kpis, ...info, nome: info.nome_parlamentar };
}

const has = (value) => value !== null && value !== undefined;
const int = (value) => formatNumber(value, 'int');
const plural = (count, one, many) => `${int(count)} ${Number(count) === 1 ? one : many}`;
const between = (start, end) => (start === end ? `em ${start}` : `entre ${start} e ${end}`);
const range = (start, end) => (Number(start) === Number(end) || start === end ? `${start}` : `${start} a ${end}`);

const hasSessions = (d) => has(d.sessoes_devidas) && Number(d.sessoes_devidas) + Number(d.sessoes_licenca) > 0;
const hasProposals = (d) => has(d.prop_ano_ini) && Number(d.total_proposicoes) > 0;
const hasExpenses = (d) => has(d.gasto_ini) && has(d.total_gasto);
const who = (d) => (d.partido ? `${d.nome} (${d.partido})` : d.nome);

function sessionsClause(d) {
	const [absences, due, leave, excused] = [d.faltas, d.sessoes_devidas, d.sessoes_licenca, d.sessoes_justificadas].map(Number);
	const period = between(d.falt_ini, d.falt_fim);
	if (due === 0) {
		const sessions = leave === 1 ? 'na única sessão plenária ordinária ou extraordinária' : `nas ${int(leave)} sessões plenárias ordinárias e extraordinárias`;
		return `esteve em licença ${sessions} do seu período de mandato ${period}, ${CMPA}`;
	}
	// Com licença, a base é menor que o mandato: a frase não pode dizer que são todas as sessões dele.
	const onLeave = leave > 0;
	const when = `${period}, ${CMPA}`;
	let text;
	if (due === 1) {
		const session = `única sessão plenária ordinária ou extraordinária ${onLeave ? 'fora de licença' : 'em que exercia o mandato'}`;
		text = absences === 0 ? `não teve falta registrada na ${session} ${when}` : `faltou à ${session} ${when}`;
	} else {
		const kind = 'sessões plenárias ordinárias e extraordinárias';
		const [inSessions, ofSessions] = onLeave
			? [`em ${int(due)} ${kind}`, `de ${int(due)} ${kind}`]
			: [`nas ${int(due)} ${kind} em que exercia o mandato`, `das ${int(due)} ${kind} em que exercia o mandato`];
		text = absences === 0 ? `não teve falta registrada ${inSessions} ${when}` : `faltou a ${int(absences)} ${ofSessions} ${when}`;
	}
	if (excused > 0) {
		if (absences > 0) text += excused === 1 ? '; outra dessas sessões foi justificada' : `; outras ${int(excused)} dessas sessões foram justificadas`;
		else text += `; ${plural(excused, 'dessas sessões foi justificada', 'dessas sessões foram justificadas')}`;
	}
	if (onLeave) text += `. A conta parte das ${int(due + leave)} sessões do seu período de mandato e desconta ${int(leave)} em que estava em licença`;
	return text;
}

function activityClause(d) {
	const parts = [];
	if (hasProposals(d)) {
		parts.push(`apresentou ${plural(d.total_proposicoes, 'proposição', 'proposições')} (${range(d.prop_ano_ini, d.prop_ano_fim)}), em autoria ou coautoria`);
	}
	if (hasExpenses(d)) {
		const spent = Number(d.total_gasto) === 0 ? 'não teve gasto lançado na' : `usou ${formatNumber(d.total_gasto, 'brl')} da`;
		parts.push(`${spent} cota mensal do gabinete (${range(d.gasto_ini, d.gasto_fim)})`);
	}
	return parts.join(', e ');
}

const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);

/** "leaves" são as linhas da consulta de afastamentos; sem elas, o resumo sai sem essa frase. */
export function profileSummary(d, leaves = []) {
	const collected = between(d.coleta_ini, d.coleta_fim);
	const activity = activityClause(d);
	if (!hasSessions(d) && !activity) {
		return [`Não há registros de sessões, proposições ou gastos de ${who(d)} nos dados da Câmara Municipal de Porto Alegre coletados ${collected}.`, leavesSentence(leaves)].filter(Boolean).join(' ');
	}
	const sentences = hasSessions(d)
		? [`${who(d)} ${sessionsClause(d)}.`, activity && `${capitalize(activity)}.`]
		: [`${who(d)} ${activity}, ${CMPA}.`];
	return [...sentences, leavesSentence(leaves), `Dados coletados ${collected}.`].filter(Boolean).join(' ');
}

// Do primeiro ao último ano com algum dado; sem dados, os anos em que o nome apareceu.
function years(d) {
	const year = (monthYear) => Number(monthYear.slice(-4));
	const found = [
		...(hasSessions(d) ? [year(d.falt_ini), year(d.falt_fim)] : []),
		...(hasProposals(d) ? [Number(d.prop_ano_ini), Number(d.prop_ano_fim)] : []),
		...(hasExpenses(d) ? [year(d.gasto_ini), year(d.gasto_fim)] : [])
	];
	if (found.length === 0) found.push(Number(d.visto_ini), Number(d.visto_fim));
	return range(Math.min(...found), Math.max(...found));
}

export function profileTitle(d) {
	const subject = hasSessions(d) || hasProposals(d) || hasExpenses(d) ? 'faltas, propostas e gastos' : 'registros na Câmara de Porto Alegre';
	return `${who(d)}: ${subject}, ${years(d)} | POA Legal`;
}

export function profileDescription(d) {
	const facts = [];
	if (hasSessions(d) && Number(d.sessoes_devidas) > 0) {
		facts.push(`${plural(d.faltas, 'falta', 'faltas')} em ${plural(d.sessoes_devidas, 'sessão', 'sessões')}`);
	}
	if (hasProposals(d)) facts.push(plural(d.total_proposicoes, 'proposição', 'proposições'));
	if (hasExpenses(d)) facts.push(`${formatNumber(d.total_gasto, 'brl')} da cota mensal`);
	const list = facts.length > 1 ? `${facts.slice(0, -1).join(', ')} e ${facts.at(-1)}` : facts[0];
	return `${who(d)}, ${years(d)}: ${list ?? 'sem registros de sessões, proposições ou gastos na Câmara de Porto Alegre'}. Site independente, com link para a fonte oficial.`;
}
