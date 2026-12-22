// Evidence formata todos os números (tabelas, BigValue, eixos e tooltips) via
// `ssf.format`, que só conhece separadores americanos (R$12,744.98, 92.1%).
// Este adaptador troca vírgula e ponto no resultado numérico para o padrão
// pt-BR (R$ 12.744,98, 92,1%) sem alterar páginas nem formatos.

const SWAP = { ',': '.', '.': ',' };
const NUMERIC_CODE = /[#0]/;
const DAY_MS = 24 * 60 * 60 * 1000;
const UNIX_EPOCH_SERIAL = 25569; // 01/01/1970 na contagem de dias do Excel

// O ssf converte datas a partir de 1899, quando o fuso daqui tinha segundos quebrados.
// O resultado sai 28 s atrasado e o dia 1º vira o mês anterior. O número de série
// calculado aqui, com a hora local da data, evita essa conversão.
function toSerial(date) {
	const local = Date.UTC(
		date.getFullYear(), date.getMonth(), date.getDate(),
		date.getHours(), date.getMinutes(), date.getSeconds(), date.getMilliseconds()
	);
	return local / DAY_MS + UNIX_EPOCH_SERIAL;
}

export function toPtBR(formatted) {
	return formatted
		.replace(/[,.]/g, (char) => SWAP[char])
		.replace(/^(-?)R\$\s?/, '$1R$ ');
}

/** Rótulo do eixo em reais: sem centavos quando o valor é inteiro, nunca em milhares ("R$ 0k"). */
export function axisBRL(value) {
	const amount = Math.abs(value).toLocaleString('pt-BR', {
		minimumFractionDigits: Number.isInteger(value) ? 0 : 2,
		maximumFractionDigits: 2
	});
	return `${value < 0 ? '-' : ''}R$ ${amount}`;
}

export function installPtBRNumbers(ssf) {
	if (!ssf || ssf.__ptBR) return;
	const original = ssf.format.bind(ssf);
	ssf.format = (code, value, options) => {
		const isDate = value instanceof Date && !Number.isNaN(value.getTime());
		const result = original(code, isDate ? toSerial(value) : value, options);
		const isNumber = typeof value === 'number' && Number.isFinite(value);
		if (!isNumber || typeof code !== 'string' || !NUMERIC_CODE.test(code)) return result;
		return typeof result === 'string' ? toPtBR(result) : result;
	};
	ssf.__ptBR = true;
}
