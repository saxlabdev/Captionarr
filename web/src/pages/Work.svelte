<script lang="ts">
	// What the work on the library does, and the answers that start and end it.
	import { onMount, tick } from 'svelte';
	import { door } from '../lib/door.svelte';
	import { live } from '../lib/live.svelte';
	import { holds, lasts, notKept, place } from '../lib/words';

	const EVERY = 5000;
	const now = $derived(live.work);
	const going = $derived(now?.answer === 'all' || (now?.answer === 'sample' && !now.end));
	const left = $derived(now ? now.ready - now.made : 0);
	let busy = $state(false);
	let no = $state('');
	let sure = $state(-1); // the order at which "all" was chosen. It is asked about once more
	let yes: HTMLElement | undefined = $state();
	let said: HTMLElement | undefined = $state();

	onMount(() => {
		const timer = setInterval(() => live.look(), EVERY);
		return () => clearInterval(timer);
	});

	async function answer(what: 'sample' | 'all' | 'stop') {
		if (busy || !now) return;
		busy = true;
		sure = -1;
		const why = await door.work(what, now.order);
		no = why ? notKept(why.reason) : '';
		if (why) await live.look();
		busy = false;
		await tick();
		if (!document.activeElement || document.activeElement === document.body) said?.focus();
	}
	async function ask() {
		sure = now?.order ?? -1;
		await tick();
		yes?.focus();
	}
	async function leave() {
		sure = -1;
		await tick();
		said?.focus();
	}
	const videos = (n: number) => `${n} ${n === 1 ? 'video' : 'videos'}`;
</script>

{#if now}
	<section aria-labelledby="work">
		<h2 id="work">Your library</h2>
		<div class="panel">
			<p class="stand" aria-live="polite" tabindex="-1" bind:this={said}>
				{#if !now.folders}Captionarr does not know your videos yet. <a href="/library">Name your library folders</a> first.
				{:else if !now.videos}No videos were found in <a href="/library">your folders</a> yet. Captionarr goes on looking.
				{:else if now.answer === 'all'}Making subtitles for everything that is ready, also for videos that come later.
				{:else if now.answer === 'sample' && !now.end}Making one sample.
				{:else if now.end === 'done' && now.sample}
					The sample is there: {now.sample.title}, {place(now.sample.season, now.sample.episode ?? '')}. Watch some of it before you go on.
				{:else if now.end === 'failed'}No sample could be made.
				{:else if now.end === 'nothing_ready'}No video was ready for a sample.
				{:else if now.answer === 'stop'}You stopped the work.
				{:else}Nothing is made until you say so. Begin with one sample.{/if}
			</p>
			{#if now.end === 'done'}
				<p class="soft">The file has the name of the video. It lies in your folder for subtitles, under the whole path of the video, or beside the video.</p>
			{/if}
			{#if now.answer === 'stop' && now.worker === 'working'}<p class="soft">The episode that it is at is still finished.</p>{/if}
			{#if holds(now, going)}<p class="holds">{holds(now, going)}</p>{/if}
			{#if now.videos}
				<p class="soft">
					{videos(now.videos)}: {now.ready} for subtitles, {now.made} of them done.
					{#if now.unread}{now.unread} not looked at yet.{/if}
					{#if now.hours && now.answer !== 'stop'}All that is left takes up to about {lasts(now.hours)} here.{/if}
				</p>
				<div class="choices">
					{#if going}
						<button class="quiet" disabled={busy} onclick={() => answer('stop')}>Stop</button>
					{:else if sure === now.order}
						<p class="sure">
							Make subtitles for {[left && videos(left), now.unread && `what fits of the ${now.unread} not looked at yet`, 'new ones later'].filter(Boolean).join(' and for ')}?
						</p>
						<button disabled={busy} bind:this={yes} onclick={() => answer('all')}>Yes, go on</button>
						<button class="quiet" onclick={leave}>Cancel</button>
					{:else}
						{#if left || now.unread}
							<button class={{ quiet: now.end === 'done' }} disabled={busy} onclick={() => answer('sample')}>
								{now.end === 'done' ? 'Make another sample' : 'Make one sample'}
							</button>
						{/if}
						<button class={{ quiet: now.end !== 'done' }} disabled={busy} onclick={ask}>Go on with all</button>
					{/if}
				</div>
			{/if}
			<p class="no" role="alert">{no}</p>
		</div>
	</section>
{/if}

<style>
	section {
		margin-top: 2rem;
	}
	h2 {
		margin-bottom: 0.6rem;
	}
	.panel {
		display: grid;
		gap: 0.7rem;
		padding: 1rem 1.1rem;
		overflow-wrap: anywhere;
	}
	.stand {
		font-weight: 600;
	}
	.choices {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
	}
	.sure {
		flex-basis: 100%;
	}
	.no:empty {
		display: none;
	}
	.no,
	.holds {
		color: var(--bad);
	}
</style>
