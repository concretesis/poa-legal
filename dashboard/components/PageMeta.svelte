<script>
	// Título e descrição calculados a partir dos dados, para páginas em que o
	// frontmatter (fixo) não serve. A página não deve declarar "title".
	import { onMount } from 'svelte';

	export let title;
	export let description;

	// Sem "title" no frontmatter, o Evidence escreve "Evidence" na aba ao abrir a
	// página no navegador. Depois de montar, o título daqui prevalece.
	let mounted = false;
	onMount(() => (mounted = true));
	$: if (mounted) document.title = title;
</script>

<svelte:head>
	<title>{title}</title>
	<meta property="og:title" content={title} />
	<meta name="twitter:title" content={title} />
	<meta name="description" content={description} />
	<meta property="og:description" content={description} />
	<meta name="twitter:description" content={description} />
</svelte:head>
