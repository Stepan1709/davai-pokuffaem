<script lang="ts">
	import Still from '#lib/art/Still.svelte';
	import Shelf from '#lib/components/Shelf.svelte';

	let { data } = $props();
	const home = $derived(data.home);
</script>

<svelte:head><title>Что приготовить сегодня? — Давай покуфаем</title></svelte:head>

<main class="container">
	<section class="hero">
		<div>
			<h1>Что приготовить сегодня?</h1>
			<p>Завтрак, обед и ужин на сегодня, а ещё праздничные подборки и каталог рецептов с поиском по тому, что есть в холодильнике.</p>
			<div class="row">
				<a class="btn" href="/catalog">Найти рецепт</a>
				<a class="btn btn-secondary" href="/collections/week">Меню на неделю</a>
			</div>
		</div>
		<div class="art-wrap"><Still variant="hero" /></div>
	</section>

	{#each home.views as view (view.id)}
		<Shelf {view} slots={home.slots} today={home.today} />
	{:else}
		<section class="empty">
			<div><Still variant="corner" /></div>
			<div>
				<h2>Подборка дня ещё собирается</h2>
				<p>Загляните в каталог: там все рецепты с поиском и фильтрами.</p>
				<a class="btn" href="/catalog">Открыть каталог</a>
			</div>
		</section>
	{/each}

	{#if data.home.specials}<p><a href="/collections">Праздничные подборки →</a></p>{/if}
</main>
