<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';

	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const person = $derived(data.person);
	const user = $derived(data.session.user);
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
			<div class="meta profile-counts">
				<span>Рецептов: {data.recipe_count}</span>
				{#if data.open}
					<a href="/u/{person.handle}/followers">Подписчиков: {data.counts.followers}</a>
					<a href="/u/{person.handle}/following">Подписок: {data.counts.following}</a>
				{:else}
					<span>Подписчиков: {data.counts.followers}</span>
					<span>Подписок: {data.counts.following}</span>
				{/if}
			</div>
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
			<div class="row">
				{#if data.own}
					<a class="btn btn-secondary" href="/settings">Настроить профиль</a>
					{#if data.closed}<a class="btn btn-secondary" href="/my/requests">Заявки на подписку</a>{/if}
				{:else if !user}
					<a class="btn" href="/auth/login?next=/u/{person.handle}">Войдите, чтобы подписаться</a>
				{:else if data.follow === 'active'}
					<form method="post" action="?/unfollow"><button class="btn btn-secondary" type="submit">Отписаться</button></form>
				{:else if data.follow === 'pending'}
					<form method="post" action="?/unfollow"><button class="btn btn-secondary" type="submit">Отменить заявку</button></form>
					<span class="muted">Ждём, когда автор примет заявку.</span>
				{:else if user.confirmed}
					<form method="post" action="?/follow">
						<button class="btn" type="submit">{data.closed ? 'Попросить подписку' : 'Подписаться'}</button>
					</form>
				{:else}
					<span class="muted">Подтвердите почту, чтобы подписываться.</span>
				{/if}
			</div>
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
