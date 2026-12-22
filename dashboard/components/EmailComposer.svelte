<script>
	import { browser } from '$app/environment';
	import { page } from '$app/stores';
	import { isReady } from './queryState.js';
	import {
		STANCES,
		TOPICS,
		buildEmail,
		buildMailto,
		hasPlaceholders,
		resolveRecipient
	} from './emailTemplates.js';

	export let offices = [];
	export let absences = [];
	export let expenses = [];
	export let bills = [];
	export let votings = [];
	export let votes = [];

	let topic = 'bairro';
	let officeId = '';
	let stance = 'apoiar';
	let billId = '';
	let votingId = '';
	let expenseId = '';
	let expenseHint = '';

	let subject = '';
	let body = '';
	let edited = false;
	let base = null;
	let copyStatus = '';

	// O contexto vem do endereço: cada botão do site abre a página já preenchida.
	// O formulário pode montar depois de a navegação terminar, por isso lê a store
	// em vez de esperar o evento. No build estático não há endereço para ler.
	let appliedSearch = '';
	$: if (browser) applyContext($page.url.search);

	function applyContext(search) {
		if (search === appliedSearch) return;
		appliedSearch = search;
		const params = new URLSearchParams(search);
		const requested = params.get('assunto');
		topic = TOPICS.some(({ id }) => id === requested) ? requested : 'bairro';
		officeId = params.get('vereador') ?? '';
		billId = params.get('proposicao') ?? '';
		votingId = params.get('votacao') ?? '';
		expenseHint = params.get('gasto') ?? '';
		expenseId = '';
		edited = false;
	}

	const rows = (query) => (isReady(query) ? Array.from(query) : []);
	const ofOffice = (query, id) => rows(query).filter((row) => row.vereador_id === id);

	$: officeRow = rows(offices).find((row) => row.vereador_id === officeId);
	$: office = officeRow ? { id: officeId, name: officeRow.nome, email: officeRow.email } : null;

	$: officeExpenses = ofOffice(expenses, officeId);
	$: if (officeExpenses.length && !officeExpenses.some((row) => row.id === expenseId)) {
		const hinted = expenseHint === 'veiculo' && officeExpenses.find((row) => row.km);
		expenseId = (hinted || officeExpenses[0]).id;
	}
	$: expenseRow = officeExpenses.find((row) => row.id === expenseId);

	$: officeBills = ofOffice(bills, officeId);
	$: if (officeBills.length && !officeBills.some((row) => row.id === billId)) {
		billId = officeBills[0].id;
	}
	$: billRow = officeBills.find((row) => row.id === billId);

	$: officeVotes = ofOffice(votes, officeId);
	$: officeVotings = office && isReady(votes)
		? rows(votings).filter((row) => officeVotes.some((vote) => vote.id === row.id))
		: rows(votings);
	$: votingRow = officeVotings.find((row) => row.id === votingId);
	$: voteRow = officeVotes.find((row) => row.id === votingId);
	$: missingVote = Boolean(office && votingId && officeVotes.length && !voteRow);

	$: absenceRow = ofOffice(absences, officeId)[0];

	$: recipient = resolveRecipient({ topic, office });
	$: template = buildEmail({
		topic,
		office,
		stance,
		absences: absenceRow && {
			count: Number(absenceRow.faltas),
			sessions: Number(absenceRow.sessoes_devidas),
			period: absenceRow.periodo
		},
		expense: expenseRow && {
			category: expenseRow.categoria,
			month: expenseRow.mes,
			amount: Number(expenseRow.valor),
			km: expenseRow.km ? Number(expenseRow.km) : null,
			source: expenseRow.fonte
		},
		bill: billRow && {
			title: billRow.titulo,
			summary: billRow.ementa,
			source: billRow.fonte
		},
		vote: votingRow &&
			voteRow && {
				title: votingRow.titulo,
				date: votingRow.data,
				choice: voteRow.voto,
				label: voteRow.voto_rotulo,
				source: votingRow.fonte
			}
	});

	// Trocar o assunto não pode apagar o que a pessoa já escreveu.
	$: if (!edited) {
		subject = template?.subject ?? '';
		body = template?.body ?? '';
		base = template;
	}
	$: outdated =
		edited && template && (template.body !== base?.body || template.subject !== base?.subject);
	$: incomplete = hasPlaceholders(subject) || hasPlaceholders(body);
	$: subject, body, (copyStatus = '');

	const short = (text) => {
		const clean = (text ?? '').replace(/^[\s\-–]+/, '');
		return clean.length > 90 ? `${clean.slice(0, 90)}…` : clean;
	};

	// Navegadores embutidos em aplicativos costumam negar a API de cópia, mas
	// ainda aceitam o comando antigo sobre um campo selecionado.
	function legacyCopy(text) {
		const previous = document.activeElement;
		const field = document.createElement('textarea');
		field.value = text;
		field.setAttribute('readonly', '');
		field.style.cssText = 'position:fixed;top:0;opacity:0;';
		document.body.append(field);
		field.select();
		const copied = document.execCommand('copy');
		field.remove();
		previous?.focus({ preventScroll: true });
		return copied;
	}

	async function copy(text, done) {
		let copied = true;
		try {
			await navigator.clipboard.writeText(text);
		} catch {
			copied = legacyCopy(text);
		}
		copyStatus = copied
			? done
			: 'O navegador não deixou copiar. Selecione o texto e copie manualmente.';
	}
</script>

<div class="cs-form">
	<div class="cs-field">
		<label for="escreva-assunto">Sobre o que você quer falar?</label>
		<select id="escreva-assunto" bind:value={topic}>
			{#each TOPICS as { id, label }}<option value={id}>{label}</option>{/each}
		</select>
	</div>

	{#if topic !== 'reclamacao'}
		<div class="cs-field">
			<label for="escreva-vereador">Para quem?</label>
			<select id="escreva-vereador" bind:value={officeId}>
				<option value="">
					{topic === 'bairro' ? 'Câmara Municipal (e-mail geral)' : 'Escolha um vereador'}
				</option>
				{#each rows(offices) as row (row.vereador_id)}
					<option value={row.vereador_id}>{row.rotulo}</option>
				{/each}
			</select>
		</div>
	{/if}

	{#if topic === 'proposicao' && office}
		{#if officeBills.length}
			<div class="cs-field">
				<label for="escreva-proposta">Qual proposta?</label>
				<select id="escreva-proposta" bind:value={billId}>
					{#each officeBills as row (row.id)}
						<option value={row.id}>{row.titulo} · {short(row.ementa)}</option>
					{/each}
				</select>
			</div>
		{:else if isReady(bills)}
			<p class="cs-field-note">Não há propostas registradas para este gabinete.</p>
		{/if}
		<fieldset class="cs-field">
			<legend>O que você quer fazer?</legend>
			<div class="cs-radio-row">
				{#each STANCES as { id, label }}
					<label><input type="radio" name="posicao" value={id} bind:group={stance} /> {label}</label>
				{/each}
			</div>
		</fieldset>
	{/if}

	{#if topic === 'votacao'}
		<div class="cs-field">
			<label for="escreva-votacao">Qual votação?</label>
			<select id="escreva-votacao" bind:value={votingId}>
				<option value="">Escolha uma votação</option>
				{#each officeVotings as row (row.id)}
					<option value={row.id}>{row.data} · {row.titulo} · {short(row.ementa)}</option>
				{/each}
			</select>
			{#if missingVote}
				<p class="cs-field-note">
					{office.name} não aparece na votação escolhida. Selecione outra votação.
				</p>
			{/if}
		</div>
	{/if}

	{#if topic === 'gastos' && office}
		{#if officeExpenses.length}
			<div class="cs-field">
				<label for="escreva-gasto">Qual gasto?</label>
				<select id="escreva-gasto" bind:value={expenseId}>
					{#each officeExpenses as row (row.id)}
						<option value={row.id}>{row.rotulo}</option>
					{/each}
				</select>
			</div>
		{:else if isReady(expenses)}
			<p class="cs-field-note">Não há gastos registrados para este gabinete nos últimos 12 meses.</p>
		{/if}
	{/if}
</div>

{#if template}
	<div class="cs-form cs-form--email">
		<div class="cs-field">
			<span class="cs-field__label">Destinatário</span>
			<p class="cs-recipient">{recipient.name}<br /><strong>{recipient.email}</strong></p>
			{#if recipient.viaChamber}
				<p class="cs-field-note">
					Não encontramos o e-mail deste gabinete no site da Câmara. A mensagem vai para o e-mail
					geral, com o nome do gabinete no assunto.
				</p>
			{/if}
			{#if topic === 'reclamacao'}
				<p class="cs-field-note">O e-mail mostra seu nome e endereço a quem recebe.</p>
			{/if}
		</div>

		{#if outdated}
			<div class="cs-notice" role="status">
				<p>Você editou o texto, então ele não mudou com a nova escolha.</p>
				<button type="button" class="cs-button cs-button--secondary" on:click={() => (edited = false)}>
					Trocar pelo novo modelo
				</button>
			</div>
		{/if}

		<div class="cs-field">
			<label for="escreva-titulo">Assunto do e-mail</label>
			<input
				id="escreva-titulo"
				type="text"
				autocomplete="off"
				bind:value={subject}
				on:input={() => (edited = true)}
			/>
		</div>

		<div class="cs-field">
			<label for="escreva-texto">Texto</label>
			<textarea
				id="escreva-texto"
				rows="16"
				autocomplete="off"
				aria-describedby="escreva-lacunas"
				bind:value={body}
				on:input={() => (edited = true)}
			></textarea>
			<p id="escreva-lacunas" class="cs-field-note">
				{incomplete
					? 'Troque os trechos entre [colchetes] pelas suas informações antes de enviar.'
					: 'Revise o texto antes de enviar.'}
			</p>
		</div>

		<div class="cs-actions">
			<a class="cs-button" href={buildMailto({ to: recipient.email, subject, body })}>
				Abrir no meu e-mail
			</a>
			<button
				type="button"
				class="cs-button cs-button--secondary"
				on:click={() => copy(body, 'Texto copiado.')}>Copiar texto</button
			>
			<button
				type="button"
				class="cs-button cs-button--secondary"
				on:click={() => copy(recipient.email, 'Endereço copiado.')}>Copiar endereço</button
			>
		</div>
		<p class="cs-field-note" aria-live="polite">{copyStatus}</p>
	</div>
{:else}
	<p class="cs-field-note">Escolha um vereador para montar o texto.</p>
{/if}
