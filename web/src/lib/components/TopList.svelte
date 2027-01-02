<script lang="ts">
	/** A top: places, dishes and points. */
	import { num } from '#lib/format.js';
	import type { Top } from '#lib/types.js';

	let { top }: { top: Top } = $props();
</script>

<ol class="top-list">
	{#each top.dishes as one, i (one.card.slug)}
		<li><span class="top-place">{i + 1}</span><a href="/recipe/{one.card.slug}/">{one.card.title}</a><strong>{num(one.points)}</strong></li>
	{/each}
</ol>
