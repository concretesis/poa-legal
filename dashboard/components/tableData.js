// Regras da tabela (CsTable.svelte), sem interface: texto de cada célula, busca,
// ordenação e CSV.
//
// Coluna: { id, title, format, type, label, text, sortBy, bar, wrap, empty, description, rowHeader }
// - empty: texto no lugar de valor ausente, na tabela e no CSV (padrão: travessão; vazio no CSV)
// - format: 'int' | 'brl' | 'pct0' | 'pct1' (pct recebe 0–1)
// - type: 'link' (id guarda o endereço; label é a coluna do rótulo, text um rótulo fixo) | 'image'
// - sortBy: coluna usada na ordenação, quando a exibida é um texto montado (datas)

export const EMPTY = '—';

const number = (options) => new Intl.NumberFormat('pt-BR', options);
const percent = (digits) => number({ style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits });
const FORMATS = {
	int: number({ maximumFractionDigits: 0 }),
	brl: number({ style: 'currency', currency: 'BRL' }),
	pct0: percent(0),
	pct1: percent(1)
};

export const isMissing = (value) => value === null || value === undefined || value === '' || Number.isNaN(value);

// O Intl usa espaço inseparável em "R$ 1,00"; o espaço comum facilita busca e cópia.
export const formatNumber = (value, format) => FORMATS[format].format(Number(value)).replace(/\u00a0/g, ' ');

export function cellText(row, column) {
	const value = row[column.id];
	if (isMissing(value)) return column.empty ?? EMPTY;
	if (column.type === 'link') {
		const label = column.label ? row[column.label] : column.text;
		return isMissing(label) ? EMPTY : String(label);
	}
	return column.format ? formatNumber(value, column.format) : String(value);
}

const fold = (text) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

export function filterRows(rows, columns, term) {
	const wanted = fold(term.trim());
	if (!wanted) return rows;
	const searchable = columns.filter((column) => column.type !== 'image' && !column.text);
	return rows.filter((row) => searchable.some((column) => fold(cellText(row, column)).includes(wanted)));
}

export function sortRows(rows, column, direction) {
	const key = column.sortBy ?? column.label ?? column.id;
	return [...rows].sort((a, b) => {
		const [x, y] = [a[key], b[key]];
		if (isMissing(x) || isMissing(y)) return Number(isMissing(x)) - Number(isMissing(y));
		if (typeof x === 'string' && typeof y === 'string') return direction * x.localeCompare(y, 'pt-BR');
		return direction * (x < y ? -1 : x > y ? 1 : 0);
	});
}

// No CSV o número vai sem formatação, mas sem a sobra do ponto flutuante (20974.660000000003).
const CSV_DIGITS = { int: 0, brl: 2, pct0: 4, pct1: 4 };
const csvValue = (value, column) => (column.format && !isMissing(value) ? Number(Number(value).toFixed(CSV_DIGITS[column.format])) : value);

export function toCsv(rows, columns) {
	const quote = (value) => `"${isMissing(value) ? '' : String(value).replaceAll('"', '""')}"`;
	const exported = columns.filter((column) => column.type !== 'image');
	return [
		exported.map((column) => quote(column.title)),
		...rows.map((row) => exported.map((column) => {
			const value = row[column.label ?? column.id];
			return quote(isMissing(value) ? column.empty : csvValue(value, column));
		}))
	]
		.map((line) => line.join(','))
		.join('\r\n');
}
