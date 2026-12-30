<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { get, type Episodes, type Show, type Sounds, type Video } from '../lib/api';
	import { door } from '../lib/door.svelte';
	import { live } from '../lib/live.svelte';
	import { asks, GIVEN, named, notKept, otherwise, place, sound, stands } from '../lib/words';

	const found = $derived(live.questions);
	const shows = $derived(found?.shows.filter((one) => Object.keys(one.open).length) ?? []);
	const videos = $derived(found?.videos.filter((one) => !one.answer) ?? []);
	const settled = $derived(found?.shows.filter((one) => !Object.keys(one.open).length) ?? []);
	const placed = $derived(found?.videos.filter((one) => one.answer) ?? []);

	const sounds = $derived(found?.sounds.filter((one) => !one.chosen.length) ?? []);
	const heard = $derived(found?.sounds.filter((one) => one.chosen.length) ?? []);

	let asked = $state(false);
	let busy = $state(false);
	let no = $state('');
	let done = $state('');
	let said: HTMLElement | undefined = $state();
	let open = $state<Episodes | null>(null); // the show that is answered by episode
	let form = $state<{ number: number; show: string; title: string; episode: string } | null>(null);
	let change = $state<number | null>(null); // the choice of sound that is changed
	const OTHER = 'other';

	onMount(async () => {
		await live.ask();
		asked = true;
	});

	async function answer(about: 'show' | 'episode' | 'video' | 'sound', body: object, kept: string) {
		if (busy) return;
		busy = true;
		no = done = '';
		const why = await door.answer(about, body);
		if (why) {
			no = notKept(why.reason);
			if (why.reason === 'changed') await live.ask();
		} else {
			done = kept;
			if (about === 'video') form = null;
			if (about === 'sound') change = null;
		}
		if (open) await episodes(open.show);
		busy = false;
		await tick();
		// The button may be gone together with its question. Then the keyboard goes on from what was said.
		if (!document.activeElement || document.activeElement === document.body) said?.focus();
	}

	async function episodes(show: number) {
		open = await get<Episodes>(`questions/${show}`).catch(() => null);
		if (!open) no = 'The episodes could not be read.';
	}

	const toggle = (show: number) => (open?.show === show ? (open = null) : episodes(show));
	const videosOf = (n: number) => `${n} ${n === 1 ? 'video' : 'videos'}`;
	const told = (what: string) => (what === 'open' ? 'the answer was taken back.' : `"${GIVEN[what as keyof typeof GIVEN]}" was kept.`);
	const forShow = (one: Show, what: string) =>
		answer('show', { show: one.show, answer: what, seen: one.answer }, `${named(one)}: ${told(what)}`);

	const choose = (one: Sounds, position: number) =>
		answer('sound', { number: one.number, position, seen: one.chosen }, `${named(one)}: sound ${position + 1} was chosen.`);

	const undo = (one: Sounds) =>
		answer('sound', { number: one.number, position: null, seen: one.chosen }, `${named(one)}: the choice was taken back. It asks again once the ${one.videos === 1 ? 'video was' : 'videos were'} read again.`);

	function begin(one: Video) {
		// The folder it lies in is a guess that the person sees and can change.
		const known = found?.known.filter((k) => one.name.startsWith(`${named(k)}/`)) ?? [];
		form = { number: one.number, show: known.length === 1 ? String(known[0]!.show) : '', title: '', episode: '' };
	}

	function name(event: SubmitEvent, one: Video) {
		event.preventDefault();
		if (!form) return;
		const which = form.show === OTHER ? { title: form.title } : { show: Number(form.show) };
		answer('video', { number: one.number, answer: 'is', episode: form.episode, ...which }, `${one.name}: your answer was kept.`);
	}
</script>

{#snippet choices(one: { yes: string | null; answer: string | null; ready?: boolean }, about: string, give: (what: string) => void)}
	<div class="choices">
		{#if one.yes && one.yes !== one.answer && !one.ready}
			<button disabled={busy} aria-label="Make subtitles: {about}" onclick={() => give(one.yes!)}>Make subtitles</button>
		{/if}
		{#if one.answer !== 'off'}
			<button class="quiet" disabled={busy} aria-label="Leave out: {about}" onclick={() => give('off')}>Leave out</button>
		{/if}
		{#if one.answer}
			<button class="quiet" disabled={busy} aria-label="Take back: {about}" onclick={() => give('open')}>Take back</button>
		{/if}
	</div>
{/snippet}

{#snippet byEpisode(one: Show)}
	<button class="quiet more" aria-expanded={open?.show === one.show} aria-label="Answer by episode: {named(one)}" onclick={() => toggle(one.show)}>
		Answer by episode
	</button>
	{#if open?.show === one.show}
		<ul class="rows inner episodes">
			{#each open.episodes as each, n (n)}
				<li>
					<div class="about">
						<strong>{place(each.season, each.episode)}</strong>
						<p class="soft">
							{stands(each)}
							{#if each.official && each.yes === 'on' && each.answer !== 'on' && !each.reasons.includes('official_captions')}It has official captions already; "Make subtitles" is for it too.{/if}
							{#if each.answer}Your answer: {GIVEN[each.answer]}.{/if}
							{#if each.item === null}Answer for the show first.{/if}
						</p>
					</div>
					{#if each.item !== null}
						{@render choices(each, `${named(one)}, ${place(each.season, each.episode)}`, (what) =>
							answer('episode', { show: one.show, item: each.item, answer: what, seen: each.answer }, `${place(each.season, each.episode)}: ${told(what)}`)
						)}
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
{/snippet}

{#snippet streams(one: Sounds)}
	<ul class="rows inner">
		{#each one.streams as each (each.position)}
			<li>
				<div class="about">
					<strong>{sound(each)}</strong>
					{#if each.title}<p class="soft">{each.title}</p>{/if}
				</div>
				{#if !one.chosen.includes(each.position)}
					<button class="quiet" disabled={busy} aria-label="Use sound {each.position + 1}: {named(one)}, {one.example}" onclick={() => choose(one, each.position)}>Use this one</button>
				{:else}<p class="soft">Chosen</p>{/if}
			</li>
		{/each}
	</ul>
{/snippet}

<h1 tabindex="-1">Questions</h1>
<p class="lead">
	{#if found && !found.open}Nothing is open. Captionarr asks here when it cannot tell whether a video gets subtitles.
	{:else if found}Videos with a question get no subtitles until it is answered. An answer starts no work by itself.
	{:else if asked}The questions could not be read. Load the page again.
	{:else}Reading what is open{/if}
</p>
<p class="said" role="alert">{no}</p>
<p class="said good" aria-live="polite" tabindex="-1" bind:this={said}>{done}</p>

{#if shows.length}
	<section aria-labelledby="shows">
		<h2 id="shows">Shows and films</h2>
		<ul class="rows panel">
			{#each shows as one (one.show)}
				{const reasons = $derived(Object.keys(one.open))}
				<li>
					<div class="about">
						<strong>{named(one)}</strong>
						{#each reasons as reason (reason)}<p>{asks(reason)} <span class="soft">{videosOf(one.open[reason]!)}</span></p>{/each}
						{#if one.yes === 'on' && one.official}
							<p class="soft">"Make subtitles" is also for {videosOf(one.official)} of it with official captions.</p>
						{/if}
						{#each otherwise(reasons, one.yes) as help (help)}<p class="soft">{help}</p>{/each}
						{#if one.own}<p class="soft">{videosOf(one.own)} of these {one.own === 1 ? 'has an answer' : 'have answers'} by episode.</p>{/if}
						{#if one.answer}<p class="soft">Your answer: {GIVEN[one.answer]}.</p>{/if}
					</div>
					{@render choices(one, named(one), (what) => forShow(one, what))}
					{@render byEpisode(one)}
				</li>
			{/each}
		</ul>
	</section>
{/if}

{#if videos.length}
	<section aria-labelledby="videos">
		<h2 id="videos">Which episode is it?</h2>
		<ul class="rows panel">
			{#each videos as one (one.number)}
				<li>
					<div class="about">
						<strong>{one.name}</strong>
						<p>{asks(one.reason)}</p>
					</div>
					{#if form?.number !== one.number}
						<div class="choices">
							<button disabled={busy} aria-label="Say which episode: {one.name}" onclick={() => begin(one)}>Say which episode</button>
							<button class="quiet" disabled={busy} aria-label="Leave out: {one.name}" onclick={() => answer('video', { number: one.number, answer: 'off' }, `${one.name}: ${told('off')}`)}>Leave out</button>
						</div>
					{:else}
						<form onsubmit={(event) => name(event, one)}>
							<label>
								<span>Show or film</span>
								<!-- svelte-ignore a11y_autofocus -- the person asked for this form just now -->
								<select bind:value={form.show} required autofocus>
									<option value="" disabled>Choose</option>
									<option value={OTHER}>Another one, not in this list</option>
									{#each found?.known ?? [] as known (known.show)}<option value={String(known.show)}>{named(known)}</option>{/each}
								</select>
							</label>
							{#if form.show === OTHER}
								<label>
									<span>Its title, with the year in brackets if you like</span>
									<input bind:value={form.title} required maxlength="200" autocomplete="off" />
								</label>
							{/if}
							<label>
								<span>Episode: S01E05, E12, OVA 1 or film</span>
								<input bind:value={form.episode} required maxlength="40" autocomplete="off" />
							</label>
							<div class="choices">
								<button disabled={busy}>Keep</button>
								<button type="button" class="quiet" onclick={() => (form = null)}>Cancel</button>
							</div>
						</form>
					{/if}
				</li>
			{/each}
		</ul>
	</section>
{/if}

{#if sounds.length}
	<section aria-labelledby="sounds">
		<h2 id="sounds">Which sound is the English dub?</h2>
		<ul class="rows panel">
			{#each sounds as one (one.number)}
				<li>
					<div class="about">
						<strong>{named(one)}</strong>
						{#each one.reasons as reason (reason)}<p>{asks(reason)}</p>{/each}
						<p class="soft">Play {one.example} to hear which one it is.{one.videos > 1 ? ` Your choice is for ${videosOf(one.videos)} with the same sounds.` : ''}</p>
					</div>
					{@render streams(one)}
				</li>
			{/each}
		</ul>
	</section>
{/if}

{#if settled.length || placed.length || heard.length}
	<section aria-labelledby="answered">
		<h2 id="answered">Answered</h2>
		<ul class="rows panel">
			{#each settled as one (one.show)}
				<li>
					<div class="about">
						<strong>{named(one)}</strong>
						<p class="soft">{GIVEN[one.answer!]}</p>
					</div>
					{@render choices(one, named(one), (what) => forShow(one, what))}
					{@render byEpisode(one)}
				</li>
			{/each}
			{#each heard as one (one.number)}
				<li>
					<div class="about">
						<strong>{named(one)}</strong>
						{#each one.streams.filter((each) => one.chosen.includes(each.position)) as each (each.position)}
							<p class="soft">Sound {sound(each)}{each.title ? `, ${each.title}` : ''}. For {videosOf(one.videos)}, for example {one.example}.</p>
						{/each}
						{#if change === one.number}<p class="soft">A subtitle that was made for the sound before stays until you delete it.</p>{/if}
					</div>
					<div class="choices">
						<button class="quiet more" aria-expanded={change === one.number} aria-label="Change the sound: {named(one)}, {one.example}" onclick={() => (change = change === one.number ? null : one.number)}>Change</button>
						<button class="quiet" disabled={busy} aria-label="Take back: {named(one)}, {one.example}" onclick={() => undo(one)}>Take back</button>
					</div>
					{#if change === one.number}{@render streams(one)}{/if}
				</li>
			{/each}
			{#each placed as one (one.number)}
				<li>
					<div class="about">
						<strong>{one.name}</strong>
						<p class="soft">
							{#if one.answer === 'off'}{GIVEN.off}
							{:else}{named(one)}, {place(one.season, one.episode ?? '')}. {one.state === 'asks' ? asks(one.reason) : ''}
								{#if one.reason === 'not_read' || one.reason === 'still_copying'}It is read once Captionarr goes on with all.{/if}
							{/if}
						</p>
					</div>
					<div class="choices">
						<button class="quiet" disabled={busy} aria-label="Take back: {one.name}" onclick={() => answer('video', { number: one.number, answer: 'open', seen: one.answer }, `${one.name}: ${told('open')}`)}>Take back</button>
					</div>
				</li>
			{/each}
		</ul>
	</section>
{/if}
{#if found?.more}<p class="lead">There is more than fits on this page. The rest follows when these are answered.</p>{/if}

<style>
	section {
		margin-top: 2rem;
	}
	h2 {
		margin-bottom: 0.6rem;
	}
	.rows > li {
		flex-wrap: wrap;
	}
	.about {
		flex: 1 1 18rem;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.choices {
		display: flex;
		flex-wrap: wrap;
		gap: 0.6rem;
	}
	.more {
		border-color: transparent;
		padding: 0;
		text-decoration: underline;
		text-underline-offset: 0.2em;
	}
	.inner,
	form {
		flex: 1 1 100%;
		min-width: 0;
	}
	.inner {
		border-top: 1px solid var(--line);
	}
	.inner li {
		padding-inline: 0;
	}
	form {
		display: grid;
		gap: 0.9rem;
		max-width: 30rem;
	}
	label span {
		display: block;
		margin-bottom: 0.3rem;
		font-size: 0.9rem;
		color: var(--soft);
	}
	input,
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
	.said:not(:empty) {
		margin-top: 0.8rem;
		color: var(--bad);
		overflow-wrap: anywhere;
	}
	.said.good:not(:empty) {
		color: var(--text);
	}
</style>
