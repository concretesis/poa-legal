<script>
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { isReady } from './queryState.js';
	import BadgePill from './BadgePill.svelte';
	import ProgressBar from './ProgressBar.svelte';

	export let tag = '';
	export let tone = 'neutral'; // 'positive' | 'info' | 'danger' | 'neutral'
	export let icon = 'check';
	export let headline = '';
	export let metric = '';
	export let metricFormat = 'raw'; // 'raw' | 'brl' | 'pct' | 'int'
	export let sublabel = '';
	export let percent = null;
	export let percentLabel = '';
	export let period = '';
	export let profileUrl = '';
	export let profileLabel = 'Perfil';
	export let sourceUrl = '';
	/** Consulta do destaque. Se ela falhar, ficam só o nome do destaque e o link da fonte. */
	export let query = null;

	const validTones = new Set(['positive', 'info', 'danger', 'neutral']);
	$: safeTone = validTones.has(tone) ? tone : 'neutral';
	$: resolvedProfileUrl = profileUrl ? addBasePath(profileUrl) : '';
	$: hasPercent = percent !== null && percent !== undefined && Number.isFinite(Number(percent));

	const brlFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
	const intFmt = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
	const pctFmt = new Intl.NumberFormat('pt-BR', {
		minimumFractionDigits: 1,
		maximumFractionDigits: 1
	});

	function formatMetric(val, fmt) {
		if (val === null || val === undefined || val === '') return '—';
		const num = Number(val);
		if (fmt === 'brl' && Number.isFinite(num)) return brlFmt.format(num);
		if (fmt === 'int' && Number.isFinite(num)) return intFmt.format(num);
		if (fmt === 'pct' && Number.isFinite(num)) return `${pctFmt.format(num)}%`;
		return String(val);
	}

	$: formattedMetric = formatMetric(metric, metricFormat);
</script>

<section class="cs-card cs-card--{safeTone}">
	<div class="cs-card__top">
		<BadgePill label={tag} tone={safeTone} {icon} />
	</div>

	{#if query === null || isReady(query)}
		<div>
			<div class="cs-card__metric">{formattedMetric}</div>
			<div class="cs-card__headline">{headline}</div>
			{#if sublabel}
				<div class="cs-card__sublabel">{sublabel}</div>
			{/if}
		</div>
	{/if}

	{#if hasPercent}
		<ProgressBar
			compact={true}
			label={percentLabel || 'Proporção'}
			value={Number(percent)}
			valueText={`${pctFmt.format(Number(percent))}%`}
			tone={safeTone}
		/>
	{/if}

	<div class="cs-card__footer">
		<span>{period ?? ''}</span>
		<span class="cs-card__links">
			{#if resolvedProfileUrl}
				<a class="cs-card__link" href={resolvedProfileUrl}>{profileLabel}</a>
			{/if}
			{#if sourceUrl}
				<a class="cs-card__link" href={sourceUrl} target="_blank" rel="noopener noreferrer">CMPA ↗</a>
			{/if}
		</span>
	</div>
</section>
