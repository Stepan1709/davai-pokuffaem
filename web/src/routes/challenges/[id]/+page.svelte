<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Medal from '#lib/components/Medal.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import { dayName, dishes, plural } from '#lib/format.js';

	let { data } = $props();
	const c = $derived(data.challenge);
	const user = $derived(data.session.user);
	const over = $derived(!c.days_left && new Date(c.ends) < new Date());
</script>

<svelte:head><title>{c.title} — Давай покуфаем</title></svelte:head>

<main class="container stack challenge-page">
	<p><a href="/challenges">Все челленджи</a></p>
	<section class="card challenge-head">
		<Medal badge={c.badge} won={c.done} size={110} />
		<div class="stack">
			<h1>{c.title}</h1>
			<p class="muted">
				{dayName(c.starts)} – {dayName(c.ends)} · {#if c.days_left === 1}последний день{:else if c.days_left}ещё {plural(c.days_left, 'день', 'дня', 'дней')}{:else if over}завершён{:else}ещё не начался{/if}
			</p>
			{#if c.description}<p class="text" style="white-space: pre-line">{c.description}</p>{/if}
			{#if c.shared}
				<Progress value={c.total} target={c.target} label="Приготовили вместе" />
			{:else if user}
				<Progress value={c.mine} target={c.target} label="Вы приготовили" />
			{/if}
			{#if c.done}<p class="challenge-done">Значок ваш! Он уже в <a href="/u/{user?.face.handle}">вашем профиле</a>.</p>{/if}
			{#if c.days_left}
				<div class="row">
					{#if !user}<a class="btn" href="/auth/login?next=/challenges/{c.id}">Войдите, чтобы участвовать</a>
					{:else if user.confirmed}<a class="btn" href="/posts/new">Написать пост</a>
					{:else}<span class="muted">Подтвердите почту, чтобы писать посты и участвовать.</span>{/if}
				</div>
			{/if}
		</div>
	</section>

	<section class="card">
		<h2>Что засчитывается</h2>
		<ul>
			<li>{c.shared ? `Общая цель: ${dishes(c.target)} на всех.` : `Цель: ${dishes(c.target)}.`}</li>
			{#each data.rules as rule (rule)}<li>{rule}.</li>{/each}
			<li>Пост с фото и прикреплённым рецептом, который видят все. Один рецепт засчитывается один раз.</li>
		</ul>
		{#if data.recipes.length}
			<h3>Подойдут, например</h3>
			<div class="tags">{#each data.recipes as recipe (recipe.slug)}<a class="chip chip-link" href="/recipe/{recipe.slug}/">{recipe.title}</a>{/each}</div>
		{:else if !over}
			<p class="muted">Подходящих рецептов на сайте пока нет. Можно <a href="/my/recipes">написать свой</a>.</p>
		{/if}
	</section>

	{#if data.counted.length}
		<section class="card">
			<h2>Ваши блюда</h2>
			<ul>{#each data.counted as dish (dish.title + dish.post_id)}<li><a href="/p/{dish.post_id}">{dish.title}</a></li>{/each}</ul>
		</section>
	{/if}

	{#if data.leaders.length}
		<section class="card">
			<h2>Кто больше приготовил</h2>
			<ol class="leaders">
				{#each data.leaders as row (row.face.id)}
					<li class={{ me: row.face.id === user?.face.id }}>
						<span class="leader-place">{row.place}</span>
						<a class="person" href="/u/{row.face.handle}"><Avatar face={row.face} size={36} /><span><strong>{row.face.name}</strong><span class="muted">@{row.face.handle}</span></span></a>
						{#if row.done}<Medal badge={c.badge} size={24} /><span class="sr-only">цель достигнута</span>{/if}
						<strong class="leader-dishes">{dishes(row.dishes)}</strong>
					</li>
				{/each}
			</ol>
			{#if data.mine && data.mine.place > data.leaders.length}<p>Ваше место: <strong>{data.mine.place}</strong> из {data.people}, {dishes(data.mine.dishes)}.</p>{/if}
		</section>
	{:else if c.shared && c.total}
		<p class="muted">Участвуют: {plural(data.people, 'человек', 'человека', 'человек')}. При общей цели вклад каждого не показываем.</p>
	{/if}
</main>
