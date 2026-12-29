<script lang="ts">
	// The folders of the library, and a way to add one of those that the worker offers.
	import { onMount, tick } from 'svelte';
	import { get, type Folders } from '../lib/api';
	import { door } from '../lib/door.svelte';
	import { live } from '../lib/live.svelte';
	import { notKept } from '../lib/words';

	const EVERY = 5000;
	const KINDS = { anime: 'Only anime', mixed: 'Other films or shows too' };
	let now = $state<Folders | null>(null);
	let open = $state(false);
	let number = $state<number | null>(null);
	let kind = $state<keyof typeof KINDS | null>(null);
	let sure = $state(false);
	let busy = $state(false);
	let no = $state('');
	let yes: HTMLElement | undefined = $state();
	let said: HTMLElement | undefined = $state();
	let turn = 0; // rises with every answer, and an older one is dropped

	const chosen = $derived(now?.offered.find((f) => f.number === number));
	const videos = (n: number) => (n ? `${n} ${n === 1 ? 'video' : 'videos'}` : 'no videos found yet');

	function take(found: Folders) {
		turn++;
		if (!now && !found.named.length) open = true;
		now = found;
		if (!chosen) {
			number = null;
			sure = false;
		}
	}
	async function look() {
		const mine = ++turn;
		const found = await get<Folders>('folders').catch(() => null);
		if (found && mine === turn) take(found);
	}
	onMount(() => {
		look();
		const timer = setInterval(() => busy || look(), EVERY);
		return () => clearInterval(timer);
	});

	async function ask(event: SubmitEvent) {
		event.preventDefault();
		no = '';
		sure = true;
		await tick();
		yes?.focus();
	}
	async function leave() {
		sure = false;
		await tick();
		said?.focus();
	}
	async function add() {
		if (busy || !chosen || !kind) return;
		busy = true;
		const why = await door.folder(chosen.number, kind, (found) => {
			number = kind = null;
			take(found);
		});
		sure = false;
		no = why ? notKept(why.reason) : '';
		if (why) await look();
		else live.look();
		busy = false;
		await tick();
		said?.focus();
	}
</script>

{#if now}
	<details class="panel" bind:open>
		<summary>Your folders ({now.named.length})</summary>
		{#if open}<div class="in">
			<div tabindex="-1" bind:this={said} class="named" role="group" aria-label="Library folders">
				{#if now.named.length}
					<ul>
						{#each now.named as folder (folder.name)}
							<li><strong>{folder.name}</strong> <span class="soft">{KINDS[folder.kind]} · {videos(folder.videos)}</span></li>
						{/each}
					</ul>
				{:else}
					<p>No folder is named yet. Choose where your videos are.</p>
				{/if}
			</div>
			{#if sure && chosen && kind}
				<div class="sure">
					<p>
						Add <strong>{chosen.name}</strong>?
						{#if kind === 'anime'}Everything in it counts as anime.{:else}Only what is known to be anime gets subtitles.{/if}
						This cannot be taken back here.
						{#if live.work?.answer === 'all'}Its subtitles are made too, because you chose "Go on with all".{/if}
					</p>
					<button disabled={busy} bind:this={yes} onclick={add}>Yes, add it</button>
					<button class="quiet" disabled={busy} onclick={leave}>Cancel</button>
				</div>
			{:else if now.offered.length}
				<form onsubmit={ask}>
					<label>
						<span>Add a folder</span>
						<select bind:value={number} required>
							<option value={null} disabled>Choose one</option>
							{#each now.offered as folder (folder.number)}<option value={folder.number}>{folder.name}</option>{/each}
						</select>
					</label>
					{#if now.more}<p class="soft">Only the first {now.offered.length} are listed.</p>{/if}
					<fieldset>
						<legend>What is in it?</legend>
						{#each Object.entries(KINDS) as [value, name] (value)}
							<label class="kind"><input type="radio" name="kind" bind:group={kind} {value} required />{name}</label>
						{/each}
					</fieldset>
					<button>Add this folder</button>
				</form>
			{:else}
				<p class="soft">
					{now.named.length ? 'There is no other folder to add.' : 'No folder can be chosen yet.'}
					The list comes from the Captionarr container, when it starts: the folder that you gave it for your videos and those
					directly in it. For any other one, use read_library.py --only-add.
				</p>
			{/if}
			<p class="no" role="alert">{no}</p>
		</div>{/if}
	</details>
{/if}

<style>
	details {
		margin-top: 1.25rem;
		padding: 0 1.1rem;
		overflow-wrap: anywhere;
	}
	summary {
		min-height: 2.75rem;
		align-content: center;
		cursor: pointer;
		font-weight: 620;
	}
	.in,
	form,
	ul {
		display: grid;
		gap: 0.8rem;
		justify-items: start;
	}
	.in {
		padding: 0.4rem 0 1.1rem;
	}
	ul {
		list-style: none;
		padding: 0;
		gap: 0.4rem;
	}
	form,
	form > label {
		width: 100%;
	}
	form > label span,
	legend {
		display: block;
		margin-bottom: 0.3rem;
		font-size: 0.9rem;
		color: var(--soft);
	}
	select {
		width: 100%;
		min-height: 2.75rem;
		padding: 0 0.8rem;
		border: 1px solid var(--edge);
		border-radius: var(--small);
		background: var(--back);
		color: var(--text);
		font: inherit;
	}
	fieldset {
		border: 0;
	}
	.kind {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		min-height: 2.75rem;
	}
	.sure {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
	}
	.sure p {
		flex-basis: 100%;
	}
	.no {
		color: var(--bad);
	}
	.no:empty {
		display: none;
	}
</style>
