<script>
	// Etapa numerada da página "Como funciona". O texto e o exemplo vêm no slot.
	export let number;
	export let title;
</script>

<li class="cs-step">
	<span class="cs-step__number" aria-hidden="true">{number}</span>
	<div class="cs-step__body">
		<h3 class="cs-step__title">{title}</h3>
		<slot />
	</div>
</li>
