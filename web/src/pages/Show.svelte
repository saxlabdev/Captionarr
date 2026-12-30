<script lang="ts">
	import { live } from '../lib/live.svelte';
	import Glossary from './Glossary.svelte';
	import Mark from '../lib/Mark.svelte';
	import Poster from '../lib/Poster.svelte';
	import { groups, sum } from '../lib/shows';
	import { episode, standing } from '../lib/words';

	let { id }: { id: number } = $props();
	const group = $derived(groups(live.items.values()).find((g) => g.items.some((i) => i.id === id)));
	const backdrop = $derived(live.art.get(group?.show ?? -1)?.backdrop);
	let broken = $state('');
	const seasons = $derived([...Map.groupBy(group?.items ?? [], (i) => i.season)]);
	const heading = (season: number | null) => (season === null ? 'Videos' : season === 0 ? 'Specials' : `Season ${season}`);
</script>

<p class="back"><a href="/library">Back to the library</a></p>
{#if group}
	<div class="hero panel">
		{#if backdrop && broken !== backdrop}
			<img src="/api/v1/artwork/{group.show}/backdrop?v={backdrop}" alt="" onerror={() => (broken = backdrop)} />
		{/if}
		<div class="art"><Poster show={group.show} /></div>
		<div class="about">
			<h1 tabindex="-1">{group.name}</h1>
			<p class="soft">{sum(group)}</p>
		</div>
	</div>
	{#each seasons as [season, items] (season)}
		<section aria-label={heading(season)}>
			<h2>{heading(season)}</h2>
			<ul class="rows panel">
				{#each items as item (item.id)}
					{const now = $derived(standing(item))}
					<li>
						<span class="episode">{item.season === null ? episode(item, item.id) : `Episode ${item.episode ?? '?'}`}</span>
						<span class="state"><Mark mark={now.mark} />
							{#if item.open || item.state === 'attention'}<a href="/review">{now.text}</a>{:else}{now.text}{/if}</span>
					</li>
				{/each}
			</ul>
		</section>
	{/each}
	{#if group.show !== null}{#key group.show}<Glossary show={group.show} />{/key}{/if}
{:else}
	<h1 tabindex="-1">Library</h1>
	<p class="lead">{live.loaded ? 'This show is not in the library.' : 'Reading the library'}</p>
{/if}

<style>
	.back a {
		display: inline-flex;
		align-items: center;
		min-height: 2.75rem;
		color: var(--soft);
	}
	.hero {
		position: relative;
		display: flex;
		align-items: end;
		gap: clamp(1rem, 3vw, 2rem);
		min-height: 19rem;
		padding: clamp(1rem, 3vw, 2rem);
		overflow: hidden;
	}
	/* It fades out before the words begin, so they are read on the plain surface in every theme. */
	.hero img {
		position: absolute;
		inset: 0 0 0 auto;
		width: 55%;
		height: 100%;
		object-fit: cover;
		mask-image: linear-gradient(to right, transparent, #000 70%);
	}
	.art {
		position: relative;
		flex: none;
		width: clamp(6.5rem, 18vw, 10.5rem);
	}
	.about {
		position: relative;
		min-width: 0;
		max-width: calc(47% - 14rem); /* up to where the backdrop begins */
		overflow-wrap: anywhere;
	}
	.hero:not(:has(> img)) .about {
		max-width: none;
	}
	.about .soft {
		margin-top: 0.5rem;
	}
	section {
		margin-top: 2rem;
	}
	h2 {
		margin-bottom: 0.6rem;
	}
	.episode {
		flex: 1;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.state {
		display: flex;
		align-items: center;
		gap: 0.5rem;
	}
	@media (max-width: 80rem) {
		.hero {
			min-height: 0;
		}
		.hero:has(> img) {
			padding-top: 11rem;
		}
		.hero img {
			inset: 0 0 auto;
			width: 100%;
			height: 10rem;
			mask-image: linear-gradient(to top, transparent, #000 60%);
		}
		.about {
			max-width: none;
		}
	}
</style>
