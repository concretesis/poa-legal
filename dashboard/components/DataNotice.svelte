<script>
	// Aviso único da página quando alguma consulta falha. Enquanto os dados carregam, não aparece.
	// tests/dataNotice.test.js confere que cada página lista todas as consultas que mostra.
	import { hasFailed } from './queryState.js';

	export let queries;
</script>

{#if queries.some(hasFailed)}
	<div class="cs-notice" role="alert" data-load-error>
		<p>Não foi possível carregar os dados desta página. Recarregue para tentar de novo.</p>
	</div>
{/if}
