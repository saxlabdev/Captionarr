<script lang="ts">
	// Decisions 0015, 0018 and 0020: one question for all of them, until it is answered. The page Access can change it later.
	import { onMount } from 'svelte';
	import { get, type Choice, type Shares } from '../lib/api';
	import { door, type No } from '../lib/door.svelte';
	import { FILES } from '../lib/words';

	let services = $state<Choice[]>([]);
	let busy = $state(false);
	let no = $state<No | null>(null);
	let proof = $state(false); // the password was typed too long ago
	let password = $state('');
	let heading: HTMLElement | undefined = $state();
	let field: HTMLInputElement | undefined = $state();
	const repair = $derived(services.find((one) => one.purpose === 'repair of misheard lines'));
	const names = $derived(services.some((one) => one.purpose === 'character names'));

	const some = $derived(services.some((one) => one.allowed));
	const said = $derived.by(() => {
		if (!no) return '';
		if (no.reason === 'password') return 'This is not the password. Nothing was changed.';
		if (no.reason === 'wait') return `Too many tries. Try again in ${no.wait} ${no.wait === 1 ? 'second' : 'seconds'}.`;
		return `${no.reason === 'files' ? FILES : 'That did not work.'} ${some ? 'Not everything was allowed.' : 'Nothing was allowed.'}`;
	});

	/** The list stays as it was read, so that nothing moves while the answer is kept. */
	const show = (now: Shares) => (services = services.map((one) => now.shares.find((other) => other.id === one.id) ?? one));

	onMount(async () => {
		try {
			services = (await get<Shares>('sharing')).shares.filter((one) => one.asks);
		} catch {
			// It is asked again when the page is loaded. Until then the page Access has the same question.
		}
		if (services.length) queueMicrotask(() => heading?.focus());
		else door.goOn();
	});

	async function answer(allow: boolean) {
		busy = true;
		no = null;
		// Also those that the other answer had reached before something failed.
		for (const one of services) if (one.asks || one.allowed !== allow) no ??= await door.share(one.id, allow, show);
		busy = false;
		if (no?.reason === 'proof') {
			no = null;
			proof = true;
			password = '';
			queueMicrotask(() => field?.focus());
		} else if (!no) await door.ask();
	}

	async function prove(event: SubmitEvent) {
		event.preventDefault();
		if (busy) return;
		busy = true;
		no = await door.prove(password);
		busy = false;
		if (no) field?.focus();
		else await answer(true);
	}
</script>

<svelte:head><title>Services · Captionarr</title></svelte:head>

{#if services.length}
	<main>
		<p class="name">Captionarr</p>
		<h1 tabindex="-1" bind:this={heading}>May Captionarr use these services?</h1>
		{#if repair}
			<p class="lead">
				<strong>{repair.recipient}</strong> gets the lines of each episode and repairs misheard ones. Without it no
				subtitles are made. It needs your key, and costs about 0.003 dollars for an episode of 25 minutes, 2 dollars a day and 10 in 30 days at most.
			</p>
		{/if}
		{#if names}
			<p class="lead">
				<strong>Character names</strong> are often misheard. With a list of them, Captionarr hears each episode a second time
				and corrects them, and some other words too. This is free, and takes about twice as long.
			</p>
		{/if}
		<p class="soft">Your answer also holds for what you add later. You can change it for each one on the page Access. What each one gets is below.</p>
		<p id="services-said" class="said" role="alert">{said}</p>
		{#if proof && some && !no}<p class="soft">Not everything was allowed.</p>{/if}
		{#if proof}
			<form method="post" onsubmit={prove}>
				<input class="unseen" type="text" name="username" value="administrator" autocomplete="username" readonly tabindex="-1" aria-hidden="true" />
				<label for="again">Your password, to allow this</label>
				<div class="line">
					<input id="again" type="password" bind:this={field} bind:value={password} required autocomplete="current-password" aria-describedby="services-said" />
					<button disabled={busy}>Allow</button>
					<button type="button" class="quiet" disabled={busy} onclick={() => answer(false)}>No</button>
					{#if no}<button type="button" class="quiet" disabled={busy} onclick={door.goOn}>Go on</button>{/if}
				</div>
			</form>
		{:else}
			<div class="line">
				<button disabled={busy} onclick={() => answer(true)}>Yes, allow them</button>
				<button class="quiet" disabled={busy} onclick={() => answer(false)}>No</button>
				{#if no}<button class="quiet" disabled={busy} onclick={door.goOn}>Go on</button>{/if}
			</div>
		{/if}
		<ul class="rows panel">
			{#each services as one (one.id)}
				<li>
					<div>
						<strong>{one.recipient}: {one.purpose}</strong>
						<p class="soft">Gets at {one.address}: {one.sends}</p>
					</div>
				</li>
			{/each}
		</ul>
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
		margin-top: 2rem;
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
	form {
		margin-top: 1.5rem;
	}
	form .line {
		margin-top: 0.35rem;
	}
	label {
		font-weight: 620;
	}
	#again {
		flex: 1 1 12rem;
		min-width: 0;
		min-height: 2.75rem;
		padding: 0 0.8rem;
		border: 1px solid var(--edge);
		border-radius: var(--small);
		background: var(--back);
		color: var(--text);
		font: inherit;
	}
	.unseen {
		position: absolute;
		width: 1px;
		height: 1px;
		padding: 0;
		border: 0;
		opacity: 0;
		pointer-events: none;
	}
</style>
