<script>
	import { onMount } from 'svelte';
	import { isReady } from './queryState.js';

	export let data = [];
	export let title = 'Gastos por categoria (QBM)';
	export let period = '';

	const CATEGORY_DESCRIPTIONS = {
		'Indenização por Uso de Veículo Particular':
			'Ressarcimento por quilômetro rodado em veículo particular utilizado no exercício do mandato.',
		Viagens: 'Passagens e diárias de viagem vinculadas à atividade parlamentar do gabinete.',
		Reprografia:
			'Cópias em preto e branco, cópias coloridas e encadernações solicitadas pelo gabinete.',
		Correios: 'Postagens de cartas e demais serviços postais utilizados pelo gabinete.',
		'Material de Expediente':
			'Materiais de escritório e insumos retirados do almoxarifado (incluindo papel couchê).',
		Telefonia: 'Serviços de telefonia móvel e dados móveis contratados para o gabinete.',
		'Produtos e Serviços de TI':
			'Serviços de internet individual e recursos de tecnologia da informação do gabinete.',
		Periódicos: 'Assinaturas de jornais, revistas e publicações periódicas.',
		'Sem categoria':
			'Lançamentos retornados pela API oficial da CMPA sem categoria raiz informada na origem.'
	};

	const DEFAULT_DESCRIPTION =
		'Despesa operacional apropriada na Quota Básica Mensal (QBM) do gabinete.';

	const brlFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
	const intFmt = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
	const pctFmt = new Intl.NumberFormat('pt-BR', {
		minimumFractionDigits: 1,
		maximumFractionDigits: 1
	});

	let openIndex = null;
	let hoveredIndex = null;
	let rootEl;

	$: rawRows = isReady(data) ? Array.from(data) : [];
	$: rows = [...rawRows]
		.map((r) => ({
			categoria: r.categoria ?? 'Sem categoria',
			lancamentos: Number(r.lancamentos ?? 0),
			valor_bruto: Number(r.valor_bruto ?? 0),
			valor_estornos: Number(r.valor_estornos ?? 0),
			valor_liquido: Number(r.valor_liquido ?? 0)
		}))
		.sort((a, b) => b.valor_liquido - a.valor_liquido);

	$: totalLiquido = rows.reduce((acc, r) => acc + Math.max(0, r.valor_liquido), 0);

	function getDescription(categoria) {
		return CATEGORY_DESCRIPTIONS[categoria] ?? DEFAULT_DESCRIPTION;
	}

	function togglePopover(idx) {
		openIndex = openIndex === idx ? null : idx;
	}

	function handleKeydown(event, idx) {
		if (event.key === 'Escape') {
			openIndex = null;
			hoveredIndex = null;
		} else if (event.key === 'Enter' || event.key === ' ') {
			event.preventDefault();
			togglePopover(idx);
		}
	}

	onMount(() => {
		const onDocClick = (event) => {
			if (rootEl && !rootEl.contains(event.target)) {
				openIndex = null;
			}
		};
		const onDocKeydown = (event) => {
			if (event.key === 'Escape') {
				openIndex = null;
				hoveredIndex = null;
			}
		};
		document.addEventListener('click', onDocClick);
		document.addEventListener('keydown', onDocKeydown);
		return () => {
			document.removeEventListener('click', onDocClick);
			document.removeEventListener('keydown', onDocKeydown);
		};
	});
</script>

{#if rows.length > 0}
	<section class="cs-expense-card" bind:this={rootEl}>
		<div class="cs-expense-card__header">
			<div>
				<h3 class="cs-expense-card__title">{title}</h3>
				{#if period}
					<div class="cs-expense-card__period">Período: {period} · Clique ou passe o mouse em ⓘ</div>
				{:else}
					<div class="cs-expense-card__period">Clique ou passe o mouse em ⓘ para ver o significado</div>
				{/if}
			</div>
			<div class="cs-expense-card__total">
				Total líquido: <strong>{brlFmt.format(totalLiquido)}</strong>
			</div>
		</div>

		<ul class="cs-expense-list">
			{#each rows as row, idx}
				{@const share = totalLiquido > 0 ? Math.max(0, Math.min(100, (row.valor_liquido / totalLiquido) * 100)) : 0}
				{@const isVisible = openIndex === idx || hoveredIndex === idx}
				<li class="cs-expense-row">
					<div class="cs-expense-row__main">
						<div class="cs-expense-row__label">
							<span class="cs-expense-row__name">{row.categoria}</span>
							<span
								class="cs-info-wrap"
								on:mouseenter={() => (hoveredIndex = idx)}
								on:mouseleave={() => (hoveredIndex = null)}
							>
								<button
									type="button"
									class="cs-info-btn"
									aria-label="O que significa {row.categoria}"
									aria-expanded={openIndex === idx}
									on:click|stopPropagation={() => togglePopover(idx)}
									on:keydown={(e) => handleKeydown(e, idx)}
								>
									<svg
										width="14"
										height="14"
										viewBox="0 0 16 16"
										fill="none"
										stroke="currentColor"
										stroke-width="1.5"
										aria-hidden="true"
									>
										<circle cx="8" cy="8" r="6.5" />
										<line x1="8" y1="7" x2="8" y2="11.5" />
										<circle cx="8" cy="4.7" r="0.8" fill="currentColor" stroke="none" />
									</svg>
								</button>
								{#if isVisible}
									<div class="cs-info-popover" role="tooltip">
										<div class="cs-info-popover__title">{row.categoria}</div>
										<p class="cs-info-popover__body">{getDescription(row.categoria)}</p>
									</div>
								{/if}
							</span>
						</div>

						<div class="cs-expense-row__values">
							<span class="cs-expense-row__meta">
								{intFmt.format(row.lancamentos)} lanç.
								{#if row.valor_estornos > 0}
									· estorno -{brlFmt.format(row.valor_estornos)}
								{/if}
							</span>
							<span class="cs-expense-row__amount">{brlFmt.format(row.valor_liquido)}</span>
							<span class="cs-expense-row__pct">{pctFmt.format(share)}%</span>
						</div>
					</div>

					<div class="cs-progress__track" style="height: 6px;">
						<div class="cs-progress__fill cs-progress__fill--info" style="width: {share}%;"></div>
					</div>
				</li>
			{/each}
		</ul>
	</section>
{/if}
