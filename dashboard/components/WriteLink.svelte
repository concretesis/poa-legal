<script>
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { writeUrl } from './emailTemplates.js';

	// Leva à página "Escreva para a Câmara" já no contexto do botão.
	export let topic;
	export let office = null;
	export let expense = null;
	export let label = 'Escrever para o gabinete';

	$: href = addBasePath(writeUrl({ assunto: topic, vereador: office, gasto: expense }));
</script>

<p class="cs-write-link"><a class="cs-button cs-button--secondary" {href}>{label}</a></p>
