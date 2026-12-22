<script>
	// Resumo citável do perfil, logo abaixo do nome. O texto vem de profileSummary.js.
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { profileSummary } from './profileSummary.js';

	export let data;
	export let leaves = [];
</script>

{#if data}
	<div class="cs-summary">
		<p class="cs-summary__text" data-profile-summary>{profileSummary(data, leaves)}</p>
		<p class="cs-summary__sources">
			Fontes oficiais:
			<a href="https://transparencia.camarapoa.rs.gov.br/vereadores/efetividade" target="_blank" rel="noopener noreferrer">faltas ↗</a>,
			<a href="https://www.camarapoa.rs.gov.br/processos" target="_blank" rel="noopener noreferrer">proposições ↗</a>
			e
			<a href="https://transparencia.camarapoa.rs.gov.br/gastos/vereadores" target="_blank" rel="noopener noreferrer">gastos ↗</a>.
			<a href={addBasePath('/como-funciona')}>Como estes dados chegam aqui</a>.
		</p>
	</div>
{/if}
