<script lang="ts">
	// The names that the lookup found for a show, and what a person corrects or leaves out. A part of the page of a show.
	import { tick } from 'svelte';
	import { get, type Name, type Names } from '../lib/api';
	import { door } from '../lib/door.svelte';
	import { notKept } from '../lib/words';

	let { show }: { show: number } = $props();
	const MOST = 200; // so many are listed at once
	const SERVICES: Record<string, string> = { wikidata: 'Wikidata', ann: 'Anime News Network', anilist: 'AniList', fandom: 'its fan wiki at Fandom' };
	const NONE: Record<string, string> = {
		no_number: 'This show has no public number, for example from TheTVDB. AniList can also find it by its title, if you allow that on the page Access.',
		unknown: 'The services for names do not know this show.',
		two_answers: 'More than one show fits, so none was used.',
		none: 'The show was found, but without names.',
		open: 'No names were looked up for this show yet.',
		unused: 'No video of this show gets a subtitle, so no names are looked up.'
	};
	let open = $state(false);
	let now = $state<Names | null>(null);
	let search = $state('');
	let correcting = $state<string | null>(null);
	let instead = $state('');
	let busy = $state(false);
	let failed = $state(false);
	let no = $state('');
	let field: HTMLInputElement | undefined = $state();
	let list: HTMLElement | undefined = $state();

	const fits = $derived(
		(now?.names ?? []).filter((n) => `${n.name}\n${n.text ?? ''}`.toLowerCase().includes(search.trim().toLowerCase()))
	);
	const named = (services: string[]) => services.map((s) => SERVICES[s] ?? s).join(' and ');
	const from = (one: Name) => {
		const found = one.services.length ? named(one.services) : 'No longer found';
		if (!one.seen) return found;
		if (one.text === one.name) return `Chosen by you. ${found}`;
		return one.text === null ? `Left out by you. ${found}` : `Corrected by you. ${found}: ${one.name}`;
	};

	async function look() {
		const found = await get<Names>(`names/${show}`).catch(() => null);
		failed = !found;
		if (found) now = found;
	}
	$effect(() => {
		if (open && !now) look();
	});

	/** Back to the row, so that the keyboard goes on where it was. */
	async function focus(name: string) {
		await tick();
		const row = [...(list?.children ?? [])].find((li) => (li as HTMLElement).dataset.name === name);
		(row?.querySelector('button') ?? list?.closest('details')?.querySelector('summary'))?.focus();
	}
	async function say(one: Name, answer: 'is' | 'out' | 'open', text?: string) {
		if (busy) return;
		busy = true;
		const why = await door.name(show, { name: one.name, answer, seen: one.seen, text }, (found) => (now = found));
		no = why ? notKept(why.reason) : '';
		if (why?.reason === 'changed') await look();
		busy = false;
		if (why && why.reason !== 'changed') return;
		correcting = null;
		await focus(one.name);
	}
	async function correct(one: Name) {
		no = '';
		correcting = one.name;
		instead = one.name;
		await tick();
		field?.select();
	}
	function cancel(one: Name) {
		no = '';
		correcting = null;
		focus(one.name);
	}
</script>

<details class="panel" bind:open>
	<summary><h2>Names</h2></summary>
	<p class="soft">
		You can allow name lookup on the Access page. The results are suggestions.
		Choose a spelling here to help Captionarr hear that name in new subtitles.
		Your choices work even with lookup off. Existing subtitles stay as they are.
	</p>
	{#if failed}<p class="no" role="alert">The names cannot be read now. Load the page again.</p>{/if}
	<p class="no" role="alert">{no}</p>
	{#if now && !now.names.length}
		<p>{NONE[now.answer] ?? 'No names were found.'}</p>
	{:else if now}
		<label>
			<span>Find a name</span>
			<input type="search" bind:value={search} autocomplete="off" />
		</label>
		<ul class="rows" bind:this={list}>
			{#each fits.slice(0, MOST) as one (one.name)}
				<li data-name={one.name}>
					{#if correcting === one.name}
						<form onsubmit={(e) => (e.preventDefault(), say(one, 'is', instead))}>
							<label><span>Write {one.name} as</span><input bind:value={instead} bind:this={field} required maxlength="120" autocomplete="off" spellcheck="false" /></label>
							<button disabled={busy || instead.trim() === one.name}>Keep</button>
							<button type="button" class="quiet" disabled={busy} onclick={() => cancel(one)}>Cancel</button>
						</form>
					{:else}
						<div class="name">
							<strong class={{ out: one.text === null }}>{one.text ?? one.name}</strong>
							<span class="soft">{from(one)}</span>
						</div>
						<div class="ways">
							{#if one.seen}
								<button class="quiet" disabled={busy} aria-label="Take back: {one.text ?? one.name}" onclick={() => say(one, 'open')}>Take back</button>
							{:else}
								<button class="quiet" disabled={busy} aria-label="Correct: {one.name}" onclick={() => correct(one)}>Correct</button>
								<button class="quiet" disabled={busy} aria-label="Use spelling: {one.name}" onclick={() => say(one, 'is', one.name)}>Use spelling</button>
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
	{#if now?.names.some((one) => one.seen)}
		<p class="soft">Take back returns the name to the list of suggestions. What you wrote stays in the private database of Captionarr.</p>
	{/if}
	{#if now?.sources.length}
		<p class="soft">
			Found at:
			{#each now.sources as one, n (one.page)}{n ? ', ' : ''}<a href={one.page} target="_blank" rel="noreferrer">{SERVICES[one.service] ?? one.service}</a>{/each}
		</p>
	{/if}
</details>

<style>
	details {
		margin-top: 2rem;
		padding: 0 1.1rem;
	}
	details[open] {
		padding-bottom: 1.1rem;
	}
	summary {
		min-height: 3.25rem;
		align-content: center;
		cursor: pointer;
	}
	h2 {
		display: inline;
	}
	p {
		margin-block: 0.75rem;
	}
	label {
		display: block;
		max-width: 34rem;
	}
	label > span {
		display: block;
		margin-bottom: 0.3rem;
		font-size: 0.9rem;
		color: var(--soft);
		overflow-wrap: anywhere;
	}
	input {
		width: 100%;
		min-height: 2.75rem;
		padding: 0 0.8rem;
		border: 1px solid var(--edge);
		border-radius: 8px;
		background: var(--back);
		color: var(--text);
		font: inherit;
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
	.ways,
	form {
		display: flex;
		flex-wrap: wrap;
		align-items: end;
		gap: 0.6rem;
	}
	form {
		width: 100%;
	}
	form label {
		flex: 1 1 14rem;
		min-width: 0;
	}
	.out {
		text-decoration: line-through;
	}
	.no {
		color: var(--bad);
	}
	.no:empty {
		display: none;
	}
</style>
