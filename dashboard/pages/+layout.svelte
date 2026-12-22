<script>
	import '@evidence-dev/tailwind/fonts.css';
	import '../app.css';
	import { EvidenceDefaultLayout } from '@evidence-dev/core-components';
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { afterNavigate, onNavigate } from '$app/navigation';
	import { page } from '$app/stores';
	import ssf from 'ssf';
	import { installPtBRNumbers } from '../components/ptBRNumbers.js';
	import ReportError from '../components/ReportError.svelte';
	import Trail from '../components/Trail.svelte';
	import { SITE_NAME, SITE_ORIGIN, siteJsonLd } from '../components/site.js';
	export let data;

	installPtBRNumbers(ssf);

	const previewImage = `${SITE_ORIGIN}${addBasePath('/og.png')}`;

	// Endereço oficial da página, sempre com a barra final, como no sitemap.
	$: pageUrl = `${SITE_ORIGIN}${$page.url.pathname.replace(/\/?$/, '/')}`;

	// O Evidence usa o "title" do frontmatter no menu e na aba. Na aba e nos buscadores
	// vale o título descritivo da prévia (og.title).
	afterNavigate(() => {
		const title = document.querySelector('meta[property="og:title"]')?.content;
		if (title) document.title = title;
	});

	// Troca de página com crossfade nativo (View Transitions API). Navegadores
	// sem suporte e quem pede menos movimento trocam de página sem animação.
	onNavigate((navigation) => {
		if (typeof document === 'undefined' || !document.startViewTransition) return;
		if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		if (navigation.from?.url.pathname === navigation.to?.url.pathname) return;

		return new Promise((resolve) => {
			document.startViewTransition(async () => {
				resolve();
				await navigation.complete;
			});
		});
	});
</script>

<svelte:head>
	<script>
		try {
			if (!localStorage.getItem('evidence-theme')) {
				localStorage.setItem('evidence-theme', 'light');
				document.documentElement.setAttribute('data-theme', 'light');
			}
		} catch (e) {}
	</script>
	<link rel="canonical" href={pageUrl} />
	<!-- Sem JavaScript não há botão "Mostrar todas": as tabelas aparecem inteiras. -->
	<noscript><style>.cs-table--collapsed .is-extra { display: table-row !important; }</style></noscript>
	{@html `<script type="application/ld+json">${JSON.stringify(siteJsonLd)}</script>`}
	<!-- Prévia do link: título e descrição vêm de cada página; o resto é comum -->
	<meta property="og:type" content="website" />
	<meta property="og:locale" content="pt_BR" />
	<meta property="og:site_name" content={SITE_NAME} />
	<meta property="og:url" content={pageUrl} />
	<meta property="og:image" content={previewImage} />
	<meta property="og:image:width" content="1200" />
	<meta property="og:image:height" content="630" />
	<meta
		property="og:image:alt"
		content="POA Legal. O que faz o seu vereador? Faltas, votos, propostas e gastos na Câmara de Porto Alegre."
	/>
	<meta name="twitter:image" content={previewImage} />
	<link rel="preconnect" href="https://fonts.googleapis.com" />
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin="anonymous" />
	<link
		href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Space+Grotesk:wght@400;500;600;700&display=swap"
		rel="stylesheet"
	/>
</svelte:head>

<EvidenceDefaultLayout
	{data}
	title="CONCRETESIS // POA LEGAL"
	homePageName="Visão Geral"
	fullWidth={true}
	hideBreadcrumbs={true}
	githubRepo="https://github.com/concretesis/poa-legal"
>
	<svelte:fragment slot="content">
		<Trail />
		<slot />
		<ReportError />
	</svelte:fragment>
</EvidenceDefaultLayout>
