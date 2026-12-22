<script lang="ts">
	/**
	 * Fruits and vegetables behind every page: three layers that drift slower than the page.
	 * A small script in app.html moves them by their data-drift speed from the first paint on.
	 */
	import { onMount } from 'svelte';
	import Fruit from './Fruit.svelte';
	import { DARK, LIGHT, SPEEDS, TILE, opacity, scatter } from './backdrop.js';

	const themes = [
		{ name: 'art-light', spots: scatter(LIGHT, 7) },
		{ name: 'art-dark', spots: scatter(DARK, 11) }
	];
	// Two copies of the tile one under the other, so that a moving layer never shows a gap.
	const copies = [0, 1];
	const height = `height: ${TILE * copies.length}px`;

	// Shown again after a page without it (cooking mode): the script places the new layers.
	onMount(() => dispatchEvent(new Event('scroll')));
</script>

<div class="backdrop" aria-hidden="true">
	{#each [0, 1, 2] as layer (layer)}
		<div class="backdrop-layer" style={height} data-drift={SPEEDS[layer]} data-tile={TILE}>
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
