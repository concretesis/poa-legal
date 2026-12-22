<script>
	// Tabela do site. Substitui o DataTable do Evidence, que no build monta as linhas antes
	// de conhecer as colunas e publica a tabela vazia. Aqui as colunas chegam prontas, e
	// todas as linhas saem no HTML. As regras (formato, busca, ordem, CSV) ficam em tableData.js.
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { hasFailed, isReady } from './queryState.js';
	import { EMPTY, cellText, isMissing, filterRows, sortRows, toCsv } from './tableData.js';

	export let data;
	export let columns;
	export let caption;
	/** Nome da tabela: identifica o CSV e a verificação do build (scripts/check-html.mjs). */
	export let name;
	/** Linhas visíveis antes do botão "Mostrar todas"; 0 mostra tudo. */
	export let limit = 0;
	export let search = false;
	export let searchLabel = 'Buscar na tabela';
	export let emptyMessage = 'Sem registros no período.';

	let rows = [];
	let failed = false;
	let loaded = false;
	let term = '';
	let sortId = null;
	let direction = 1;
	let expanded = false;

	$: if (data?.fetch) data.fetch();
	// Enquanto uma nova consulta carrega (filtro da página), as linhas anteriores ficam na tela.
	$: failed = hasFailed(data);
	$: if (isReady(data)) {
		rows = Array.from(data);
		loaded = true;
	}

	$: sortColumn = columns.find((column) => column.id === sortId);
	$: found = filterRows(rows, columns, term);
	$: shown = sortColumn ? sortRows(found, sortColumn, direction) : found;
	$: collapsible = limit > 0 && shown.length > limit;
	$: described = columns.filter((column) => column.description);
	$: maxOf = Object.fromEntries(
		columns.filter((column) => column.bar).map((column) => [column.id, Math.max(0, ...rows.map((row) => Number(row[column.id]) || 0))])
	);

	function toggleSort(column) {
		direction = sortId === column.id ? -direction : 1;
		sortId = column.id;
	}

	const barWidth = (row, column, max) => (max > 0 ? Math.max(0, Math.min(100, (Number(row[column.id]) / max) * 100)) : 0);

	function download() {
		const blob = new Blob(['\ufeff', toCsv(shown, columns)], { type: 'text/csv;charset=utf-8' });
		const link = document.createElement('a');
		link.href = URL.createObjectURL(blob);
		link.download = `poa-legal-${name}.csv`;
		link.click();
		URL.revokeObjectURL(link.href);
	}
</script>

<!-- Na falha não escreve nada: o aviso é um só por página (DataNotice). -->
{#if failed || !loaded}
	<!-- sem dados para mostrar -->
{:else if rows.length === 0}
	<p class="cs-table-empty" data-empty-table={name}>{emptyMessage}</p>
{:else}
	<div class="cs-table-wrap">
		{#if search}
			<label class="cs-table-search">
				<span>{searchLabel}</span>
				<input type="search" bind:value={term} autocomplete="off" />
			</label>
		{/if}
		<!-- svelte-ignore a11y-no-noninteractive-tabindex -->
		<div class="cs-table-scroll" id="tabela-{name}" role="region" aria-label={caption} tabindex="0">
			<table class="cs-table" class:cs-table--collapsed={collapsible && !expanded} data-table={name} data-rows={data.length}>
				<caption><span>{caption}</span></caption>
				<thead>
					<tr>
						{#each columns as column}
							<th
								scope="col"
								class:is-number={column.format}
								aria-sort={sortId === column.id ? (direction === 1 ? 'ascending' : 'descending') : undefined}
							>
								{#if column.type === 'image' || column.text}
									{column.title}
								{:else}
									<button type="button" on:click={() => toggleSort(column)}>
										{column.title}<span class="cs-table__arrow" aria-hidden="true">{sortId === column.id ? (direction === 1 ? '↑' : '↓') : ''}</span>
									</button>
								{/if}
							</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each shown as row, index}
						<tr class:is-extra={limit > 0 && index >= limit}>
							{#each columns as column}
								<svelte:element
									this={column.rowHeader ? 'th' : 'td'}
									scope={column.rowHeader ? 'row' : undefined}
									class:is-number={column.format}
									class:is-wrap={column.wrap}
									class:is-missing={column.empty && isMissing(row[column.id])}
									class:is-bar={column.bar}
									style={column.bar ? `--bar: ${barWidth(row, column, maxOf[column.id]).toFixed(1)}%` : undefined}
								>
									{#if column.type === 'image'}
										{#if row[column.id]}<img src={row[column.id]} alt="" loading="lazy" height="36" />{:else}{EMPTY}{/if}
									{:else if column.type === 'link' && row[column.id]}
										{#if row[column.id].startsWith('/')}
											<a href={addBasePath(row[column.id])}>{cellText(row, column)}</a>
										{:else}
											<a href={row[column.id]} target="_blank" rel="noopener noreferrer">{cellText(row, column)}</a>
										{/if}
									{:else}
										{cellText(row, column)}
									{/if}
								</svelte:element>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		{#if term}
			<p class="cs-table-status" role="status">
				{shown.length === 0 ? 'Nenhum resultado para a busca.' : `${shown.length} de ${rows.length} linhas.`}
			</p>
		{/if}
		<div class="cs-table-actions">
			{#if collapsible}
				<button type="button" aria-expanded={expanded} on:click={() => (expanded = !expanded)}>
					{expanded ? `Mostrar só ${limit}` : `Mostrar todas (${shown.length})`}
				</button>
			{/if}
			<button type="button" on:click={download}>Baixar CSV</button>
		</div>
		{#if described.length > 0}
			<details class="cs-howto">
				<summary>O que significa cada coluna</summary>
				<dl class="cs-table-notes">
					{#each described as column}
						<div><dt>{column.title}</dt><dd>{column.description}</dd></div>
					{/each}
				</dl>
			</details>
		{/if}
	</div>
{/if}
