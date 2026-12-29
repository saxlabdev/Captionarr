<script lang="ts">
	// The names of a show: what the lookup found, and what a person adds, corrects or leaves out.
	import { onMount, tick } from 'svelte';
	import { get, type Name, type Names, type ShowNames } from '../lib/api';
	import { door } from '../lib/door.svelte';
	import { namesIn } from '../lib/names';
	import { notKept } from '../lib/words';

	const MOST = 200; // so many are listed at once
	const SERVICES: Record<string, string> = { wikidata: 'Wikidata', ann: 'Anime News Network' };
	const NONE: Record<string, string> = {
		no_number: 'The lookup needs the public number of this show, for example from TheTVDB, and its files have none.',
		unknown: 'Wikidata does not know this show by its number.',
		two_answers: 'Wikidata has more than one entry for this show, so none was used.',
		none: 'The show was found, but without names.',
		open: 'Nobody was asked for this show yet.',
		unused: 'No video of this show gets a subtitle, so nobody is asked.'
	};
	let all = $state<ShowNames | null>(null);
	let show = $state<number | null>(null);
	let now = $state<Names | null>(null);
	let text = $state('');
	let search = $state('');
	let correcting = $state<string | null>(null);
	let instead = $state('');
	let busy = $state(false);
	let failed = $state(false);
	let no = $state('');
	let heading: HTMLElement | undefined = $state();
	let field: HTMLInputElement | undefined = $state();
	let turn = 0; // an answer about a show that was left is dropped

	const there = $derived(new Set(now?.names.flatMap((n) => [n.name, n.text ?? n.name])));
	const pasted = $derived(namesIn(text));
	const fresh = $derived(pasted.filter((name) => !there.has(name)));
	const fits = $derived(
		(now?.names ?? []).filter((n) => `${n.name}\n${n.text ?? ''}`.toLowerCase().includes(search.trim().toLowerCase()))
	);
	const count = (n: number) => `${n} ${n === 1 ? 'name' : 'names'}`;
	const from = (one: Name) =>
		one.text === null ? 'Left out by you'
		: !one.services.length ? (one.text === one.name ? 'Added by you' : `Corrected by you from ${one.name}`)
		: one.seen ? `Corrected by you. ${one.services.map((s) => SERVICES[s] ?? s).join(' and ')}: ${one.name}`
		: one.services.map((s) => SERVICES[s] ?? s).join(' and ');

	async function list() {
		const found = await get<ShowNames>('names').catch(() => null);
		failed = !found;
		if (found) all = found;
	}
	async function look() {
		const mine = ++turn;
		const found = show === null ? null : await get<Names>(`names/${show}`).catch(() => null);
		if (mine !== turn) return;
		failed = show !== null && !found;
		now = found;
	}
	function choose() {
		now = null;
		text = search = no = '';
		correcting = null;
		look();
	}
	onMount(async () => {
		await list();
		if (all?.shows.length !== 1) return;
		show = all.shows[0]!.show;
		look();
	});

	async function send(end: 'add' | 'say', body: object): Promise<boolean> {
		if (busy || !now) return false;
		busy = true;
		const mine = ++turn;
		const why = await door.names(now.show, end, body, (found) => {
			if (mine === turn) now = found;
		});
		no = why ? notKept(why.reason) : '';
		if (why?.reason === 'changed' && mine === turn) await look();
		if (!why) await list();
		busy = false;
		if (!why) {
			correcting = null;
			await tick();
			heading?.focus();
		}
		return !why;
	}
	async function add(event: SubmitEvent) {
		event.preventDefault();
		if (fresh.length && (await send('add', { names: fresh }))) text = '';
	}
	const say = (one: Name, answer: 'is' | 'out' | 'open', written?: string) =>
		send('say', { name: one.name, answer, seen: one.seen, text: written });
	async function correct(one: Name) {
		correcting = one.name;
		instead = one.name;
		await tick();
		field?.focus();
	}
</script>

<h1 tabindex="-1">Names</h1>
<p class="lead">
	Names are often misheard. If the English translation in a video has a name from this list, Captionarr hears the episode
	a second time and corrects it. That takes about twice as long. Subtitles that are already made stay as they are.
</p>

{#if failed}<p class="no" role="alert">The names cannot be read now. Load the page again.</p>{/if}
{#if all && !all.shows.length}
	<p class="panel empty">There are no shows yet. They appear once Captionarr looked at your library.</p>
{:else if all}
	<label class="which">
		<span>Show</span>
		<select bind:value={show} onchange={choose} disabled={busy}>
			<option value={null} disabled>Choose one</option>
			{#each all.shows as one (one.show)}
				<option value={one.show}>{one.title}{one.year ? ` (${one.year})` : ''} · {count(one.found)} found{one.own ? `, ${one.own} by you` : ''}</option>
			{/each}
		</select>
	</label>
{/if}

{#if now}
	<form class="panel paste" onsubmit={add}>
		<label>
			<span>Add names</span>
			<textarea bind:value={text} rows="5" autocomplete="off" spellcheck="false" aria-describedby="how"></textarea>
		</label>
		<p class="soft" id="how">
			One a line, or with commas between them. You can paste a list that you copied from a wiki. What is in brackets
			or after a dash is dropped. Places, groups and special words count too.
		</p>
		<div aria-live="polite">
			{#if text.trim()}
				<p>
					{#if fresh.length}<strong>{count(fresh.length)}:</strong> {fresh.slice(0, MOST).join(' · ')}{fresh.length > MOST ? ' …' : ''}.{:else}No new name in it.{/if}
					{#if pasted.length > fresh.length}<span class="soft">{count(pasted.length - fresh.length)} already in the list.</span>{/if}
				</p>
			{/if}
		</div>
		<button disabled={busy || !fresh.length}>{fresh.length ? `Add ${count(fresh.length)}` : 'Add'}</button>
	</form>
	<p class="no" role="alert">{no}</p>

	<h2 tabindex="-1" bind:this={heading}>{now.title}: {count(now.names.length)}</h2>
	{#if !all?.lookup && now.sources.length}
		<p class="soft">The online lookup is not allowed, so only your own names and corrections are used. <a href="/access">Change it on the page Access</a></p>
	{:else if !now.sources.length}
		<p class="soft">
			The lookup found no names.
			{#if all?.lookup}{NONE[now.answer] ?? ''}{:else}It is not allowed. <a href="/access">Change it on the page Access</a>{/if}
		</p>
	{/if}
	{#if now.names.length}
		<label class="which">
			<span>Find a name</span>
			<input type="search" bind:value={search} autocomplete="off" />
		</label>
		<ul class="rows panel">
			{#each fits.slice(0, MOST) as one (one.name)}
				<li>
					{#if correcting === one.name}
						<form class="line" onsubmit={(e) => (e.preventDefault(), say(one, 'is', instead))}>
							<label><span>Write {one.name} as</span><input bind:value={instead} bind:this={field} required maxlength="120" autocomplete="off" spellcheck="false" /></label>
							<button disabled={busy || instead.trim() === one.name}>Keep</button>
							<button type="button" class="quiet" disabled={busy} onclick={() => (correcting = null)}>Cancel</button>
						</form>
					{:else}
						<div class="name">
							<strong class={{ out: one.text === null }}>{one.text ?? one.name}</strong>
							<span class="soft">{from(one)}</span>
						</div>
						<div class="ways">
						{#if one.seen}
							<button class="quiet" disabled={busy} aria-label="{one.services.length ? 'Take back' : 'Remove'}: {one.text ?? one.name}" onclick={() => say(one, 'open')}>{one.services.length ? 'Take back' : 'Remove'}</button>
						{:else}
							<button class="quiet" disabled={busy} aria-label="Correct: {one.name}" onclick={() => correct(one)}>Correct</button>
							<button class="quiet" disabled={busy} aria-label="Leave out: {one.name}" onclick={() => say(one, 'out')}>Leave out</button>
						{/if}
						</div>
					{/if}
				</li>
			{:else}
				<li class="soft">No name fits this search.</li>
			{/each}
		</ul>
		{#if fits.length > MOST}<p class="soft">Only the first {MOST} of {fits.length} are listed. Search for the others.</p>{/if}
	{/if}
	{#if now.sources.length}
		<p class="soft sources">
			Found at:
			{#each now.sources as one, n (one.page)}{n ? ', ' : ''}<a href={one.page} target="_blank" rel="noreferrer">{SERVICES[one.service] ?? one.service}</a>{/each}
		</p>
	{/if}
{/if}

<style>
	label > span {
		display: block;
		margin-bottom: 0.3rem;
		font-size: 0.9rem;
		color: var(--soft);
	}
	select,
	input,
	textarea {
		width: 100%;
		min-height: 2.75rem;
		padding: 0 0.8rem;
		border: 1px solid var(--edge);
		border-radius: 8px;
		background: var(--back);
		color: var(--text);
		font: inherit;
	}
	textarea {
		padding-block: 0.6rem;
		resize: vertical;
	}
	.which {
		display: block;
		max-width: 34rem;
		margin: 1.25rem 0;
	}
	.paste {
		display: grid;
		gap: 0.8rem;
		justify-items: start;
		padding: 1.1rem;
		overflow-wrap: anywhere;
	}
	.paste label {
		width: 100%;
	}
	h2 {
		margin: 1.75rem 0 0.6rem;
		overflow-wrap: anywhere;
	}
	li {
		flex-wrap: wrap;
	}
	.name {
		flex: 1 1 12rem;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.name span {
		display: block;
		font-size: 0.9rem;
	}
	.ways {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
	}
	.out {
		text-decoration: line-through;
	}
	.line {
		display: flex;
		flex-wrap: wrap;
		align-items: end;
		gap: 0.6rem;
		width: 100%;
	}
	.line label {
		flex: 1 1 14rem;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.no {
		margin-top: 1rem;
		color: var(--bad);
	}
	.no:empty {
		display: none;
	}
	.sources {
		margin-top: 1rem;
	}
</style>
