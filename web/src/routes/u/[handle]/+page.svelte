<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';

	let { data } = $props();
	const person = $derived(data.person);
</script>

<svelte:head><title>{person.name} (@{person.handle}) — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<section class="card profile-head">
		<Avatar face={person} size={112} />
		<div class="stack profile-text">
			<div>
				<h1>{person.name}</h1>
				<p class="muted">@{person.handle}{#if data.closed} · закрытый профиль{/if}</p>
			</div>
			{#if data.bio}<p class="profile-bio">{data.bio}</p>{/if}
			<div class="meta"><span>Рецептов: {data.recipe_count}</span></div>
			{#if data.own}<p><a class="btn btn-secondary" href="/settings">Настроить профиль</a></p>{/if}
		</div>
	</section>

	<h2>Рецепты</h2>
	{#if data.cards.length}
		<div class="grid">
			{#each data.cards as card (card.slug)}<RecipeCard {card} />{/each}
		</div>
		{#if data.next_cursor}
			<p><a class="btn btn-secondary" href="?cursor={encodeURIComponent(data.next_cursor)}">Показать ещё</a></p>
		{/if}
	{:else}
		<p class="muted">Здесь пока нет рецептов.</p>
	{/if}
</main>
