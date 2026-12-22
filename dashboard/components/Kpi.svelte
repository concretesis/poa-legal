<script>
	import { isReady } from './queryState.js';

	export let label;
	export let value;
	export let format = 'int'; // 'int' | 'brl' | 'pct' (pct recebe 0–100)
	export let note = '';
	export let href = '';
	/** Consulta do valor. Se ela falhar, ficam só o rótulo e o link da fonte. */
	export let query = null;

	const intFmt = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
	// Valores grandes em forma compacta ("R$ 717,9 mil"); o valor exato fica no title.
	const brlFmt = new Intl.NumberFormat('pt-BR', {
		style: 'currency',
		currency: 'BRL',
		notation: 'compact',
		maximumFractionDigits: 1
	});
	const pctFmt = new Intl.NumberFormat('pt-BR', {
		style: 'percent',
		minimumFractionDigits: 1,
		maximumFractionDigits: 1
	});
	const brlExact = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

	$: num = Number(value);
	$: shown =
		value === null || value === undefined || !Number.isFinite(num)
			? '—'
			: format === 'brl'
				? brlFmt.format(num).replace(/\u00a0(mil|mi|bi)$/, ' $1')
				: format === 'pct'
					? pctFmt.format(num / 100)
					: intFmt.format(num);
</script>

<div class="cs-kpi">
	{#if query === null || isReady(query)}
		<div class="cs-kpi__value" title={format === 'brl' && Number.isFinite(num) ? brlExact.format(num) : undefined}>
			{shown}
		</div>
	{/if}
	<div class="cs-kpi__label">
		{#if href}
			<a href={href} target="_blank" rel="noopener noreferrer">{label}</a>
		{:else}
			{label}
		{/if}
	</div>
	{#if note}
		<div class="cs-kpi__note">{note}</div>
	{/if}
</div>
