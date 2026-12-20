<script>
	// Convite para avisar sobre erros, no fim de todas as páginas (ver +layout.svelte).
	import { page } from '$app/stores';
	import { buildErrorReport } from './errorReport.js';
	import { CONTACT_EMAIL } from './site.js';
</script>

{#if CONTACT_EMAIL}
<aside class="cs-report" aria-labelledby="encontrou-um-erro">
	<p id="encontrou-um-erro" class="cs-report__title">Encontrou um erro neste site?</p>
	<p>
		Escreva para <a href={buildErrorReport($page.url.pathname)}>{CONTACT_EMAIL}</a> e conte o que está errado.
		Se puder, mande o link do documento oficial.
	</p>
</aside>
{/if}
