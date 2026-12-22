<script>
	// Afastamentos do vereador, dentro do item "Situação" do perfil, com link para o relatório.
	import { leaveLabel, leaveReports } from './leaves.js';

	export let leaves;
</script>

{#if leaves.length > 0}
	<ul class="cs-leaves">
		{#each leaves as leave}
			{@const reports = leaveReports(leave)}
			<li>
				{leaveLabel(leave)}. {reports.length > 1 ? 'Relatórios' : 'Relatório'} de
				{#each reports as report, index}{index > 0 ? ' e ' : ''}<a href={report.url} target="_blank" rel="noopener noreferrer">{report.month} ↗</a>{/each}
			</li>
		{/each}
	</ul>
{/if}
