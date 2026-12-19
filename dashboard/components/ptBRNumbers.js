// Evidence formata todos os números (tabelas, BigValue, eixos e tooltips) via
// `ssf.format`, que só conhece separadores americanos (R$12,744.98, 92.1%).
// Este adaptador troca vírgula e ponto no resultado numérico para o padrão
// pt-BR (R$ 12.744,98, 92,1%) sem alterar páginas nem formatos.

const SWAP = { ',': '.', '.': ',' };
const NUMERIC_CODE = /[#0]/;

export function toPtBR(formatted) {
	return formatted
		.replace(/[,.]/g, (char) => SWAP[char])
		.replace(/^(-?)R\$\s?/, '$1R$ ');
}

export function installPtBRNumbers(ssf) {
	if (!ssf || ssf.__ptBR) return;
	const original = ssf.format.bind(ssf);
	ssf.format = (code, value, options) => {
		const result = original(code, value, options);
		const isNumber = typeof value === 'number' && Number.isFinite(value);
		if (!isNumber || typeof code !== 'string' || !NUMERIC_CODE.test(code)) return result;
		return typeof result === 'string' ? toPtBR(result) : result;
	};
	ssf.__ptBR = true;
}
