<script>
	// Seção da página inicial organizada como pergunta de quem visita o painel.
	// A resposta (calculada a partir dos dados) e o conteúdo vêm no slot.
	export let id;
	export let question;
</script>

<section class="cs-q" aria-labelledby="{id}-titulo">
	<h2 id="{id}-titulo" class="cs-q__question">{question}</h2>
	<div class="cs-q__body">
		<slot />
	</div>
</section>
