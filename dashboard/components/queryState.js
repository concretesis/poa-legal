// Estado das consultas da página. Uma consulta do Evidence que falha continua parecendo uma
// lista vazia: sem esta conferência, a página mostraria "undefined", zero ou "sem registros"
// no lugar do que não carregou. Usado por DataNotice, WhenLoaded, CsTable, ChartNote e cartões.

export const hasFailed = (query) => Boolean(query?.error);

/**
 * Carregada e sem erro. Durante a carga, o Evidence já informa o número de linhas, mas com
 * valores vazios: percorrer a consulta antes disso também mostra "undefined" e zeros.
 * Uma lista comum, sem "dataLoaded", já está pronta.
 */
export const isReady = (query) => Boolean(query) && !query.error && (query.dataLoaded ?? true);

/** Linhas prontas para mostrar, ou nenhuma. Ler a primeira é o que faz o Evidence buscar os dados. */
export function loadedRows(query) {
	void query?.[0];
	return isReady(query) ? Array.from(query) : [];
}

const isBlank = (value) => value === null || value === undefined || value === '' || Number.isNaN(value);

/**
 * Trecho de texto que só aparece inteiro: fill`, de ${inicio} a ${fim}` vira '' se faltar um valor.
 * Serve para legendas e títulos em que o resto do texto é fixo.
 */
export function fill(strings, ...values) {
	if (values.some(isBlank)) return '';
	return strings.reduce((text, part, index) => text + values[index - 1] + part);
}
