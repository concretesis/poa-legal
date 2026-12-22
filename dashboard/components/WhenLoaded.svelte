<script>
	// Mostra o conteúdo só com todas as consultas carregadas e sem erro.
	// Não escreve nada na falha: o aviso é um só por página (DataNotice).
	import { isReady } from './queryState.js';

	export let queries;
</script>

{#if queries.every(isReady)}
	<slot />
{/if}
