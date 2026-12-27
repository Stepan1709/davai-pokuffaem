<script lang="ts">
	import YearStory from '#lib/components/YearStory.svelte';
	import { dishes } from '#lib/format.js';
	import { slides } from '#lib/year.js';

	let { data } = $props();
	const user = $derived(data.session.user);
	const title = $derived(`${data.person.name}: год у плиты ${data.year}`);
</script>

<svelte:head>
	<title>{title} — Давай покуфаем</title>
	<meta name="robots" content="noindex" />
	<meta property="og:title" content={title} />
	<meta property="og:description" content={data.summary.dishes ? `Приготовлено ${dishes(data.summary.dishes)}. Посмотрите, каким был этот год на кухне.` : 'Посмотрите, каким был этот год на кухне.'} />
</svelte:head>

<main class="container year-page">
	<h1 class="sr-only">{title}</h1>
	<YearStory slides={slides(data.summary, data.year, data.person.name)}>
		{#snippet last()}
			<p class="year-label">А у вас?</p>
			<h2 class="long">Каким был ваш год на кухне?</h2>
			<div class="row">
				{#if user?.year.latest}
					<a class="btn" href="/my/year">Посмотреть свои итоги</a>
				{:else if user}
					<a class="btn" href="/catalog">Выбрать, что приготовить</a>
				{:else}
					<a class="btn" href="/auth/register">Начать готовить с нами</a>
				{/if}
				<a class="btn btn-secondary" href="/u/{data.person.handle}">Страница автора</a>
			</div>
		{/snippet}
	</YearStory>
</main>
