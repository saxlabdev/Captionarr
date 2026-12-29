<script lang="ts">
	import { onMount } from 'svelte';
	import type { Item } from '../lib/api';
	import Folders from './Folders.svelte';
	import Reasons from './Reasons.svelte';
	import { live } from '../lib/live.svelte';
	import Mark from '../lib/Mark.svelte';
	import Poster from '../lib/Poster.svelte';
	import { groups, news, sum } from '../lib/shows';
	import { noPosters, show } from '../lib/words';

	const FILTERS = {
		all: 'All',
		attention: 'Needs you',
		busy: 'Working or waiting',
		done: 'Done'
	};
	let filter = $state<keyof typeof FILTERS>('all');
	let search = $state('');

	const fits = (item: Item) =>
		(filter === 'all' ||
			(filter === 'attention' && (item.state === 'attention' || item.open > 0)) ||
			(filter === 'busy' && (item.state === 'working' || item.state === 'waiting')) ||
			(filter === 'done' && item.state === 'idle' && item.subtitle)) &&
		show(item).toLowerCase().includes(search.trim().toLowerCase());
	const shows = $derived(groups(live.items.values()).filter((group) => group.items.some(fits)));
	onMount(() => void live.pictures());
</script>

{#snippet about()}
	<Folders />
	<Reasons />
{/snippet}

<h1 tabindex="-1">Library</h1>
<p class="lead">Are names wrong in the subtitles? <a href="/names">See and add the names of a show</a></p>
{#if live.loaded && !live.items.size}{@render about()}{/if}
<form role="search" onsubmit={(e) => e.preventDefault()}>
	<label>
		<span>Find a show</span>
		<input type="search" bind:value={search} autocomplete="off" />
	</label>
	<fieldset>
		<legend>Which ones</legend>
		{#each Object.entries(FILTERS) as [value, name] (value)}
			<label class="choice"><input type="radio" name="which" bind:group={filter} {value} /><span>{name}</span></label>
		{/each}
	</fieldset>
</form>

{#if shows.length}
	<ul class="grid">
		{#each shows as group (group.id)}
			{const fresh = $derived(news(group))}
			<li>
				<a href="/library/{group.id}">
					<Poster show={group.show} />
					{#if fresh}<span class="news"><Mark mark={fresh.mark} />{fresh.text}</span>{/if}
					<strong>{group.name}</strong>
					<span class="soft">{sum(group)}</span>
				</a>
			</li>
		{/each}
	</ul>
{:else}
	<p class="panel empty">
		{!live.loaded ? 'Reading the library' : live.items.size ? 'No episode fits this search.' : 'There are no episodes yet. They appear once Captionarr looked at a video.'}
	</p>
{/if}
{#each live.sources as source (source.name)}
	{const why = $derived(noPosters(source))}
	{#if why}<p class="lead">{why} {#if source.state === 'off'}<a href="/access">Open Access</a>{/if}</p>{/if}
{/each}
{#if live.items.size}<div class="more">{@render about()}</div>{/if}

<style>
	form {
		display: flex;
		flex-wrap: wrap;
		align-items: end;
		gap: 1rem 1.5rem;
		margin: 1.25rem 0 2rem;
	}
	form span,
	legend {
		font-size: 0.85rem;
		color: var(--soft);
	}
	input[type='search'] {
		display: block;
		width: min(18rem, 100%);
		min-height: 2.75rem;
		margin-top: 0.3rem;
		padding: 0 0.8rem;
		border: 1px solid var(--edge);
		border-radius: var(--small);
		background: var(--panel);
		color: var(--text);
		font: inherit;
	}
	fieldset {
		border: 0;
		display: flex;
		flex-wrap: wrap;
		gap: 0.4rem;
	}
	legend {
		margin-bottom: 0.3rem;
	}
	.choice {
		position: relative;
		cursor: pointer;
	}
	.choice input {
		position: absolute;
		inset: 0;
		margin: 0;
		opacity: 0;
		cursor: pointer;
	}
	.choice span {
		display: flex;
		align-items: center;
		min-height: 2.75rem;
		padding: 0 0.9rem;
		border: 1px solid var(--edge);
		border-radius: var(--small);
		font-size: 0.95rem;
	}
	.choice input:checked + span {
		background: var(--fill);
		border-color: var(--fill);
		color: var(--on-fill);
		font-weight: 620;
	}
	.choice input:focus-visible + span {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(9.5rem, 40%), 1fr));
		gap: 1.5rem 1rem;
	}
	.grid a {
		position: relative;
		display: grid;
		color: var(--text);
		text-decoration: none;
	}
	.grid a:hover strong {
		text-decoration: underline;
		text-underline-offset: 0.2em;
	}
	.grid strong {
		margin-top: 0.6rem;
		font-weight: 620;
		line-height: 1.3;
		overflow-wrap: anywhere;
	}
	.grid .soft {
		font-size: 0.85rem;
	}
	.news {
		position: absolute;
		top: 0.5rem;
		left: 0.5rem;
		display: flex;
		align-items: center;
		gap: 0.4rem;
		padding: 0.2rem 0.6rem;
		border: 1px solid var(--line);
		border-radius: var(--pill);
		background: var(--back);
		font-size: 0.8rem;
		font-weight: 620;
	}
	.more {
		margin-top: 2.5rem;
	}
</style>
