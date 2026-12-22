<script lang="ts">
	import { num } from '#lib/format.js';
	import type { Card } from '#lib/types.js';

	let { card }: { card: Card } = $props();
</script>

<a class="dish" href="/recipe/{card.slug}/">
	<h3>{card.title}</h3>
	<div class="meta">
		{#if card.minutes}<span>⏱ {card.minutes} мин</span>{/if}
		{#if card.cuisine}<span>{card.cuisine}</span>{/if}
		<span>{num(Math.round(card.kcal))} ккал на порцию</span>
		{#if card.likes}<span title="Лайков">♡ {card.likes}</span>{/if}
		{#if card.views}<span title="Просмотров">👁 {card.views}</span>{/if}
	</div>
	{#if card.problems.length}<span class="field-error">Вам не подходит: {card.problems.join('; ')}</span>{/if}
</a>
