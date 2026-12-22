<script lang="ts">
	/** Fruits and vegetables behind every page: three layers that drift slower than the page. */
	import { onMount } from 'svelte';
	import Fruit from './Fruit.svelte';
	import { DARK, LIGHT, TILE, opacity, scatter, shift } from './backdrop.js';

	const themes = [
		{ name: 'art-light', spots: scatter(LIGHT, 7) },
		{ name: 'art-dark', spots: scatter(DARK, 11) }
	];
	// Two copies of the tile one under the other, so that a moving layer never shows a gap.
	const copies = [0, 1];
	const layers: HTMLDivElement[] = [];

	onMount(() => {
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
		let waiting = false;
		const move = () => {
			waiting = false;
			const scroll = window.scrollY;
			layers.forEach((layer, index) => {
				layer.style.transform = `translate3d(0, ${shift(scroll, index)}px, 0)`;
			});
		};
		const onScroll = () => {
			if (!waiting) {
				waiting = true;
				requestAnimationFrame(move);
			}
		};
		move();
		window.addEventListener('scroll', onScroll, { passive: true });
		return () => window.removeEventListener('scroll', onScroll);
	});
</script>

<div class="backdrop" aria-hidden="true">
	{#each [0, 1, 2] as layer (layer)}
		<div class="backdrop-layer" style="height: {TILE * copies.length}px" bind:this={layers[layer]}>
			{#each themes as theme (theme.name)}
				<div class={theme.name}>
					{#each copies as copy (copy)}
						{#each theme.spots.filter((spot) => spot.layer === layer) as spot, i (i)}
							<svg
								class={['backdrop-fruit', { 'wide-only': spot.wide }]}
								viewBox="0 0 100 100"
								style="left: {spot.x}%; top: {spot.y + copy * TILE}px; width: {spot.size}px; height: {spot.size}px; opacity: {opacity(layer)}"
							>
								<Fruit kind={spot.kind} rotate={spot.rotate} />
							</svg>
						{/each}
					{/each}
				</div>
			{/each}
		</div>
	{/each}
</div>
