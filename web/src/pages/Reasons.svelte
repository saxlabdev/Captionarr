<script lang="ts">
	// Every video of the library by the reason why it has a subtitle or none. Nothing is asked for before it is opened.
	import { get, type Listed, type Reason, type Reasons } from '../lib/api';
	import Mark from '../lib/Mark.svelte';
	import { groupMark, seen, why } from '../lib/words';

	const EVERY = 5000;
	const STEP = 200;
	let open = $state(false);
	let now = $state<Reasons | null>(null);
	let list = $state<Listed | null>(null);
	let chosen = $state('');
	let limit = $state(STEP);
	let lost = $state(false);
	let turn = 0; // rises with every question, and an older answer is dropped

	const key = (one: Reason) => `${one.state}/${one.reason}`;

	async function look() {
		const mine = ++turn;
		const of = chosen;
		try {
			const [all, some] = await Promise.all([
				get<Reasons>('videos'),
				of ? get<Listed>(`videos/${of}?limit=${limit}`) : null
			]);
			if (mine !== turn) return;
			now = all;
			list = some;
			lost = false;
		} catch {
			if (mine === turn) lost = true;
		}
	}
	function choose(one: Reason) {
		chosen = chosen === key(one) ? '' : key(one);
		limit = STEP;
		list = null;
		look();
	}
	function more() {
		limit += STEP;
		look();
	}
	$effect(() => {
		if (!open) return;
		look();
		const timer = setInterval(look, EVERY);
		return () => {
			clearInterval(timer);
			turn++;
		};
	});
</script>

<details class="panel" bind:open>
	<summary>Why a video has a subtitle or none</summary>
	{#if open}<div class="in">
		{#if now}
			<ul class="groups">
				{#each now.groups as one (key(one))}
					<li>
						<button class="quiet" aria-expanded={chosen === key(one)} onclick={() => choose(one)}>
							<Mark mark={groupMark(one)} /><span>{why(one)}</span><strong>{one.videos}</strong>
						</button>
						{#if chosen === key(one)}
							{#if one.state === 'asks'}<p><a href="/questions">Answer it under Questions</a></p>{/if}
							{#if list}
								<ul class="videos">
									{#each list.rows as video, n (n)}<li>{seen(video)}</li>{/each}
								</ul>
								{#if list.videos > list.rows.length}
									<p class="soft">{list.rows.length} of {list.videos} are listed.</p>
									<button onclick={more}>Show more</button>
								{/if}
							{:else if !lost}<p class="soft">Reading the list</p>{/if}
						{/if}
					</li>
				{:else}
					<li>No video was found yet.</li>
				{/each}
			</ul>
		{:else if !lost}<p class="soft">Reading the library</p>{/if}
		{#if lost}<p class="lost" role="alert">This could not be read just now. It is tried again.</p>{/if}
	</div>{/if}
</details>

<style>
	details {
		margin-top: 1rem;
		padding: 0 1.1rem;
		overflow-wrap: anywhere;
	}
	summary {
		min-height: 2.75rem;
		align-content: center;
		cursor: pointer;
		font-weight: 620;
	}
	.in {
		padding: 0.4rem 0 1.1rem;
	}
	ul {
		list-style: none;
		padding: 0;
	}
	.groups {
		display: grid;
		gap: 0.5rem;
	}
	.groups > li > button.quiet {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		width: 100%;
		text-align: left;
	}
	button span {
		flex: 1;
		min-width: 0;
	}
	.groups p,
	.videos {
		margin: 0.6rem 0;
	}
	.videos li {
		padding: 0.35rem 0;
		border-top: 1px solid var(--edge);
	}
	.lost {
		margin-top: 0.6rem;
		color: var(--bad);
	}
</style>
