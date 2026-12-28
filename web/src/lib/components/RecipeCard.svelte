<script lang="ts">
	import { lasting, num } from '#lib/format.js';
	import MatchChip from './MatchChip.svelte';
	import type { Card } from '#lib/types.js';

	/** counts: false where the likes and views stand under the card (the feed). */
	let { card, counts = true }: { card: Card; counts?: boolean } = $props();
</script>

<a class="dish" href="/recipe/{card.slug}/">
	<h3>{card.title}</h3>
	<div class="meta">
		<MatchChip percent={card.match} />
		{#if card.minutes}<span>⏱ {lasting(card.minutes)}</span>{/if}
		{#if card.cuisine}<span>{card.cuisine}</span>{/if}
		<span>{num(Math.round(card.kcal))} ккал на порцию</span>
		{#if counts && card.likes}<span title="Лайков">♡ {card.likes}</span>{/if}
		{#if counts && card.views}<span title="Просмотров">👁 {card.views}</span>{/if}
	</div>
	{#if card.problems.length}<span class="field-error ym-hide-content">Вам не подходит: {card.problems.join('; ')}</span>{/if}
</a>
