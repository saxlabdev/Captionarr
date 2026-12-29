<script lang="ts">
	// Decisions 0015 and 0018: one question, once, right after the password was chosen. The page Access can change it later.
	import { onMount } from 'svelte';
	import { get, type Choice, type Shares } from '../lib/api';
	import { door, type No } from '../lib/door.svelte';
	import { FILES } from '../lib/words';

	let services = $state<Choice[]>([]);
	let busy = $state(false);
	let no = $state<No | null>(null);
	let heading: HTMLElement | undefined = $state();
	const some = $derived(services.some((one) => one.allowed));

	const show = (now: Shares) => (services = now.shares.filter((one) => one.purpose === 'character names'));

	onMount(async () => {
		try {
			show(await get<Shares>('sharing'));
		} catch {
			// The page Access has the same question.
		}
		if (services.length) queueMicrotask(() => heading?.focus());
		else door.asks = false;
	});

	async function yes() {
		busy = true;
		no = null;
		for (const one of services) if (!one.allowed) no ??= await door.share(one.id, true, show);
		busy = false;
		if (!no) door.asks = false;
	}
</script>

<svelte:head><title>Character names · Captionarr</title></svelte:head>

{#if services.length}
	<main>
		<p class="name">Captionarr</p>
		<h1 tabindex="-1" bind:this={heading}>Look up character names online?</h1>
		<p class="lead">
			Names are often misheard. With a list of the characters, Captionarr hears each episode a second time and corrects
			them, and some other words too. This takes about twice as long.
		</p>
		<ul class="rows panel">
			{#each services as one (one.id)}
				<li>
					<div>
						<strong>{one.recipient}</strong>
						<p class="soft">Gets at {one.address}: {one.sends}</p>
					</div>
				</li>
			{/each}
		</ul>
		<p class="soft">Your answer also holds for what you add later. Everything else works without it, and you can change it on the page Access.</p>
		<p class="said" role="alert">
			{no ? `${no.reason === 'files' ? FILES : 'That did not work.'} ${some ? 'Not everything was allowed.' : 'Nothing was allowed.'}` : ''}
		</p>
		<div class="line">
			<button disabled={busy} onclick={yes}>Yes, look them up</button>
			<button class="quiet" disabled={busy} onclick={() => (door.asks = false)}>{some ? 'Go on' : 'No'}</button>
		</div>
	</main>
{/if}

<style>
	main {
		width: min(100%, 34rem);
		margin: 0 auto;
		padding: clamp(2rem, 14vh, 9rem) 1rem 3rem;
	}
	.name {
		margin-bottom: 1.5rem;
		font-weight: 720;
		font-size: 1.15rem;
		letter-spacing: -0.02em;
	}
	ul {
		margin: 1.5rem 0 1rem;
	}
	li > div {
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.said:not(:empty) {
		margin-top: 1rem;
		color: var(--bad);
	}
	.line {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
		margin-top: 1.5rem;
	}
</style>
