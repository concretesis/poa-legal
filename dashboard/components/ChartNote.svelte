<script>
	// Legenda visível de um gráfico: aponta para a tabela da mesma página com os mesmos números.
	// scripts/check-html.mjs confere, no build, que todo gráfico tem legenda e que a tabela existe.
	import { isReady } from './queryState.js';

	/** Atributo "name" do CsTable com os números. */
	export let table;
	/** Consulta do gráfico: sem linhas não há gráfico, e a legenda não aparece. */
	export let data;
	/** Consulta da tabela, quando não é a do gráfico: sem ela o link não teria destino. */
	export let source = data;
	/** Texto do link, depois de "Os números deste gráfico estão na". */
	export let label;

	// A tabela pode estar em um recolhível fechado. O foco vai para ela pelo próprio link.
	function reveal() {
		const box = document.getElementById(`tabela-${table}`)?.closest('details');
		if (box) box.open = true;
	}
</script>

{#if isReady(data) && isReady(source) && data.length > 0}
	<p class="cs-chart-note">Os números deste gráfico estão na <a class="markdown" href="#tabela-{table}" data-chart-table={table} on:click={reveal}>{label}</a>.</p>
{/if}
