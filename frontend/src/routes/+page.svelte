<script lang="ts">
	import Still from '#lib/art/Still.svelte';
	import type { CollectionView } from '#lib/types.js';

	let { data } = $props();
	const home = $derived(data.home);

	const day = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', timeZone: 'UTC' });

	function heading(view: CollectionView): string {
		if (view.kind === 'birthday') return view.title || 'С днём рождения!';
		if (view.kind === 'special') return view.title;
		if (view.day === home.today) return 'Сегодня';
		return view.day ? day.format(new Date(view.day + 'T00:00:00Z')) : 'Подборка';
	}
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
		<section class="shelf">
			<div class="shelf-head">
				<h2>{heading(view)}</h2>
				{#if view.kind === 'birthday'}<span class="chip">подборка ко дню рождения</span>{/if}
			</div>
			{#if view.dishes.length}
				<div class="grid">
					{#each view.dishes as dish (dish.recipe_id)}
						<a class="dish" href="/recipe/{dish.slug}/">
							{#if dish.slot}<span class="chip">{home.slots[dish.slot] ?? dish.slot}</span>{/if}
							<h3>{dish.title}</h3>
							<div class="meta">
								{#if dish.minutes}<span>⏱ {dish.minutes} мин</span>{/if}
								<span>{Math.round(dish.kcal)} ккал на порцию</span>
							</div>
							{#if dish.replaced}<span class="muted">Заменили блюдо: прежнее вам не подходит по анкете.</span>{/if}
						</a>
					{/each}
				</div>
			{:else}
				<p class="muted">Пока нет блюд.</p>
			{/if}
			{#if view.missing.length}
				<p class="muted">Не нашли подходящей замены: {view.missing.join(', ')}.</p>
			{/if}
		</section>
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

	<p><a href="/collections">Праздничные подборки и кухни мира →</a></p>
</main>
