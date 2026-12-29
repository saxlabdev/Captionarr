<script lang="ts">
	// The poster of a show, or a quiet tile where there is none. The title stands beside it, so it says nothing itself.
	import { live } from './live.svelte';

	let { show }: { show: number | null | undefined } = $props();
	const version = $derived(live.art.get(show ?? -1)?.poster);
	let broken = $state('');
</script>

<span class="poster" aria-hidden="true">
	{#if version && broken !== version}
		<img src="/api/v1/artwork/{show}/poster?v={version}" alt="" loading="lazy" onerror={() => (broken = version)} />
	{:else}
		<svg viewBox="0 0 32 32"><path d="M7 17h11M21.5 17H25M7 23h5M15.500 23H25" /></svg>
	{/if}
</span>

<style>
	.poster {
		display: grid;
		place-items: center;
		width: 100%;
		aspect-ratio: 2 / 3;
		overflow: hidden;
		border-radius: var(--small);
		background: var(--panel);
		box-shadow: inset 0 0 0 1px var(--line);
	}
	img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	svg {
		width: 45%;
		fill: none;
		stroke: var(--line);
		stroke-width: 2.5;
		stroke-linecap: round;
	}
</style>
