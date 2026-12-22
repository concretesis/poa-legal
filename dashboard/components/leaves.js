// Texto dos afastamentos do perfil (consulta "afastamentos"). O conteúdo da nota do relatório não
// chega aqui: ela pode citar saúde ou processo judicial, e o link leva ao PDF da Câmara.
const LEAVE = 'licenca_cargo_publico';
const ENDED = 'mandato_encerrado';

const period = ({ inicio, fim }) => (fim ? `de ${inicio} a ${fim}` : `a partir de ${inicio}`);

/** Linha do afastamento, abaixo de "Situação". */
export function leaveLabel(leave) {
	if (leave.tipo === LEAVE) return `Licença para cargo público ${period(leave)}${leave.cargo ? ` (${leave.cargo})` : ''}`;
	if (leave.tipo === ENDED) return `Mandato encerrado em ${leave.inicio}`;
	return 'Há uma nota da Câmara sobre este mandato';
}

/** Relatórios que informam o começo e o fim, sem repetir o mesmo PDF. */
export function leaveReports(leave) {
	const reports = [{ month: leave.relatorio_inicio, url: leave.url_inicio }];
	if (leave.url_fim && leave.url_fim !== leave.url_inicio) reports.push({ month: leave.relatorio_fim, url: leave.url_fim });
	return reports;
}

export const hasOpenLeave = (leaves) => leaves.some((leave) => leave.tipo === LEAVE && !leave.fim);

/** Frase do resumo do perfil; vazia quando não há licença nem fim de mandato. */
export function leavesSentence(leaves) {
	const onLeave = leaves.filter((leave) => leave.tipo === LEAVE);
	const periods = onLeave.map(period);
	const list = periods.length > 1 ? `${periods.slice(0, -1).join(', ')} e ${periods.at(-1)}` : periods[0];
	const verb = onLeave.some((leave) => leave.fim) ? 'Esteve' : 'Entrou';
	return [
		list && `${verb} em licença para exercer cargo público ${list}.`,
		...leaves.filter((leave) => leave.tipo === ENDED).map((leave) => `O mandato foi encerrado em ${leave.inicio}.`)
	].filter(Boolean).join(' ');
}
