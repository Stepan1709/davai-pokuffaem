<script lang="ts">
	import type { CollectionView } from '#lib/types.js';
	import { dayName } from '#lib/format.js';
	import Dish from './Dish.svelte';

	let { view, slots, today }: { view: CollectionView; slots: Record<string, string>; today: string } = $props();

	const heading = $derived(
		view.kind === 'birthday'
			? view.title || 'С днём рождения!'
			: view.kind === 'special'
				? view.title
				: view.day === today
					? 'Сегодня'
					: view.day
						? dayName(view.day)
						: 'Подборка'
	);
</script>

<section class="shelf">
	<div class="shelf-head">
		<h2>{heading}</h2>
		{#if view.kind === 'birthday'}<span class="chip">подборка ко дню рождения</span>{/if}
	</div>
	{#if view.dishes.length}
		<div class={['grid', { 'day-grid': view.kind === 'daily' }]}>
			{#each view.dishes as dish (dish.recipe_id)}<Dish {dish} {slots} />{/each}
		</div>
	{:else}
		<p class="muted">Пока нет блюд.</p>
	{/if}
	{#if view.missing.length}<p class="muted">Не нашли подходящей замены: {view.missing.join(', ')}.</p>{/if}
</section>
