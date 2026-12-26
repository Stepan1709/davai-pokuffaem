<script lang="ts">
	import ChallengeCard from '#lib/components/ChallengeCard.svelte';
	import type { Challenge } from '#lib/types.js';

	let { data } = $props();
	const parts = $derived<[string, Challenge[]][]>([['Скоро', data.upcoming], ['Завершились', data.past]]);
</script>

<svelte:head><title>Челленджи — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<div class="page-head section-head"><h1>Челленджи</h1></div>
	<p class="muted challenge-how">Приготовьте подходящее блюдо и напишите пост с фото и рецептом: он засчитается сам, записываться не нужно. Один рецепт засчитывается один раз.</p>
	{#if data.current.length}
		<div class="challenges">{#each data.current as challenge (challenge.id)}<ChallengeCard {challenge} />{/each}</div>
	{:else}
		<p>Сейчас челленджей нет{data.upcoming.length ? ', но скоро начнутся новые.' : '. Загляните позже.'}</p>
	{/if}
	{#each parts as [title, list] (title)}
		{#if list.length}
			<h2>{title}</h2>
			<div class="challenges">{#each list as challenge (challenge.id)}<ChallengeCard {challenge} />{/each}</div>
		{/if}
	{/each}
</main>
