<script>
	export let label = '';
	export let value = 0;
	export let valueText = '';
	export let subtext = '';
	export let tone = 'info'; // 'positive' | 'info' | 'danger' | 'neutral'
	export let compact = false;

	const validTones = new Set(['positive', 'info', 'danger', 'neutral']);
	$: safeTone = validTones.has(tone) ? tone : 'info';
	$: numeric = Number(value ?? 0);
	$: clamped = Number.isFinite(numeric) ? Math.max(0, Math.min(100, numeric)) : 0;
</script>

{#if compact}
	<div>
		{#if label || valueText}
			<div class="cs-progress__header">
				<span class="cs-progress__label">{label}</span>
				{#if valueText}
					<span class="cs-progress__value" style="font-size: 0.78rem;">{valueText}</span>
				{/if}
			</div>
		{/if}
		<div
			class="cs-progress__track"
			role="progressbar"
			aria-label={label || 'Percentual'}
			aria-valuenow={Math.round(clamped * 10) / 10}
			aria-valuemin={0}
			aria-valuemax={100}
		>
			<div class="cs-progress__fill cs-progress__fill--{safeTone}" style="width: {clamped}%;"></div>
		</div>
	</div>
{:else}
	<div class="cs-progress-card">
		<div class="cs-progress__header">
			<span class="cs-progress__label">{label}</span>
			<span class="cs-progress__value">{valueText || `${clamped.toFixed(1)}%`}</span>
		</div>
		<div
			class="cs-progress__track"
			role="progressbar"
			aria-label={label}
			aria-valuenow={Math.round(clamped * 10) / 10}
			aria-valuemin={0}
			aria-valuemax={100}
		>
			<div class="cs-progress__fill cs-progress__fill--{safeTone}" style="width: {clamped}%;"></div>
		</div>
		{#if subtext}
			<div class="cs-progress__subtext">{subtext}</div>
		{/if}
	</div>
{/if}
