<script lang="ts">
	/** The badge of a challenge: a medal on a ribbon with a fruit of the site; grey until it is won. */
	import Fruit, { type Kind } from '#lib/art/Fruit.svelte';

	let { badge, won = true, size = 64 }: { badge: string; won?: boolean; size?: number } = $props();
</script>

<svg class={['medal', won && 'won']} viewBox="0 0 100 120" width={size} height={size * 1.2} aria-hidden="true">
	<path class="medal-ribbon" d="M28 70L18 116L36 106L48 118L54 76ZM72 70L82 116L64 106L52 118L46 76Z" />
	<circle class="medal-rim" cx="50" cy="46" r="45" />
	<circle class="medal-face" cx="50" cy="46" r="37" />
	<Fruit kind={badge as Kind} x={24} y={20} size={52} />
</svg>
