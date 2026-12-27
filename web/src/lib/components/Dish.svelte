<script lang="ts">
	import { lasting } from '#lib/format.js';
	import type { Dish } from '#lib/types.js';

	let { dish, slots }: { dish: Dish; slots: Record<string, string> } = $props();
</script>

<a class="dish" href="/recipe/{dish.slug}/">
	{#if dish.slot}<span class="chip">{slots[dish.slot] ?? dish.slot}</span>{/if}
	<h3>{dish.title}</h3>
	<div class="meta">
		{#if dish.minutes}<span>⏱ {lasting(dish.minutes)}</span>{/if}
		<span>{Math.round(dish.kcal)} ккал на порцию</span>
	</div>
	{#if dish.replaced}<span class="muted">Заменили блюдо: прежнее вам не подходит по анкете.</span>{/if}
</a>
