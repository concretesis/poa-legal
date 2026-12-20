<script>
	import { page } from '$app/stores';
	import { addBasePath } from '@evidence-dev/sdk/utils/svelte';
	import { buildTrail } from './breadcrumbs.js';

	$: trail = buildTrail($page.url.pathname);
</script>

{#if trail.length > 0}
	<nav class="cs-trail" aria-label="Você está em">
		<ol>
			{#each trail as item}
				<li>
					{#if item.href}
						<a href={addBasePath(item.href)}>{item.name}</a>
					{:else}
						<span aria-current="page">{item.name}</span>
					{/if}
				</li>
			{/each}
		</ol>
	</nav>
{/if}
