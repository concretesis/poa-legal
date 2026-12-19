<script>
	export let label = '';
	export let detail = '';
	export let tone = 'neutral'; // 'positive' | 'info' | 'danger' | 'neutral'
	export let icon = 'check'; // 'check' | 'alert' | 'law' | 'doc' | 'coin' | 'zero' | 'swap'

	const validTones = new Set(['positive', 'info', 'danger', 'neutral']);
	$: safeTone = validTones.has(tone) ? tone : 'neutral';
</script>

<span class="cs-badge cs-badge--{safeTone}">
	<svg
		width="12"
		height="12"
		viewBox="0 0 16 16"
		fill="none"
		stroke="currentColor"
		stroke-width="1.75"
		stroke-linecap="square"
		stroke-linejoin="miter"
		aria-hidden="true"
	>
		{#if icon === 'check'}
			<polyline points="3 8.5 6.5 12 13 4.5" />
		{:else if icon === 'alert'}
			<path d="M8 2.5L14 13.5H2L8 2.5Z" />
			<line x1="8" y1="6.5" x2="8" y2="9.8" />
			<circle cx="8" cy="11.6" r="0.6" fill="currentColor" stroke="none" />
		{:else if icon === 'law'}
			<line x1="2.5" y1="13.5" x2="13.5" y2="13.5" />
			<line x1="8" y1="3" x2="8" y2="13.5" />
			<line x1="3.5" y1="5" x2="12.5" y2="5" />
			<path d="M3.5 5L2 9H5L3.5 5Z" />
			<path d="M12.5 5L11 9H14L12.5 5Z" />
		{:else if icon === 'doc'}
			<path d="M4 2H10L13 5V14H4V2Z" />
			<line x1="6" y1="8" x2="11" y2="8" />
			<line x1="6" y1="11" x2="10" y2="11" />
		{:else if icon === 'coin'}
			<circle cx="8" cy="8" r="5.5" />
			<line x1="8" y1="4.8" x2="8" y2="11.2" />
			<path d="M6.4 6.2H9.2C9.8 6.2 10.2 6.6 10.2 7.1C10.2 7.6 9.8 8 9.2 8H6.8C6.2 8 5.8 8.4 5.8 8.9C5.8 9.4 6.2 9.8 6.8 9.8H9.6" />
		{:else if icon === 'zero'}
			<circle cx="8" cy="8" r="5.5" />
			<line x1="4.5" y1="11.5" x2="11.5" y2="4.5" />
		{:else if icon === 'swap'}
			<polyline points="4 5.5 12.5 5.5" />
			<polyline points="10 3 12.5 5.5 10 8" />
			<polyline points="12 10.5 3.5 10.5" />
			<polyline points="6 8 3.5 10.5 6 13" />
		{/if}
	</svg>
	<span>{label}</span>
	{#if detail}
		<span class="cs-badge__detail">· {detail}</span>
	{/if}
</span>
