<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import Avatar from '#lib/components/Avatar.svelte';
	import Check from '#lib/components/Check.svelte';
	import Field from '#lib/components/Field.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import InviteDialog from '#lib/components/InviteDialog.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';
	import RecipePicker from '#lib/components/RecipePicker.svelte';
	import { plural } from '#lib/format.js';
	import type { FoundRecipe } from '#lib/server/posts.js';

	let { data, form } = $props();
	const own = $derived(data.role === 'owner');
	const inside = $derived(own || data.role === 'member');
	const others = $derived([
		...data.members.filter((person) => person.id !== data.owner.id).map((person) => ({ person, waiting: false })),
		...data.invited.map((person) => ({ person, waiting: true }))
	]);
	let live = $state(false);
	let inviting = $state(false);
	let picking = $state(false);
	let problem = $state('');
	onMount(() => (live = true));

	async function add(recipe: FoundRecipe) {
		problem = '';
		const reply = await fetch(`/my/boards/for/${recipe.slug}`, {
			method: 'POST',
			headers: { 'content-type': 'application/json' },
			body: JSON.stringify({ board: data.id })
		}).catch(() => null);
		if (reply?.ok) await invalidateAll();
		else problem = ((await reply?.json().catch(() => null)) as { error?: string } | null)?.error ?? 'Не удалось добавить рецепт.';
	}
</script>

<svelte:head>
	<title>{data.title} — Давай покуфаем</title>
	<meta name="robots" content="noindex" />
</svelte:head>

<main class="container stack">
	<div class="page-head">
		<h1>{data.title}</h1>
		<p class="muted">
			{#if own}Ваша доска{:else}Доска <a href="/u/{data.owner.handle}">@{data.owner.handle}</a>{/if} · {plural(data.count, 'участник', 'участника', 'участников')}{data.open ? ' · открыта всем' : ''}
		</p>
	</div>
	{#if form && 'error' in form && form.error}<Notice>{form.error}</Notice>{/if}
	{#if problem}<Notice>{problem}</Notice>{/if}

	{#if data.role === 'invited'}
		<section class="card board-call">
			<Avatar face={data.owner} size={44} />
			<p><strong>{data.owner.name}</strong> зовёт вас собирать рецепты вместе.</p>
			<div class="row">
				<form method="post" action="?/accept"><button class="btn" type="submit">Принять</button></form>
				<form method="post" action="?/decline"><button class="btn btn-secondary" type="submit">Отказаться</button></form>
			</div>
		</section>
	{:else}
		{#if inside}
			<div class="row board-bar">
				<ul class="board-people" aria-label="Участники">
					{#each data.members as person (person.id)}<li><a href="/u/{person.handle}" title="{person.name} (@{person.handle})" aria-label={person.name}><Avatar face={person} size={36} /></a></li>{/each}
				</ul>
				{#if data.items.length}<a class="btn btn-secondary with-icon" href="/boards/{data.id}/shopping"><Icon name="basket" /> Список покупок</a>{/if}
				{#if live}
					<button class="btn" type="button" onclick={() => (picking = true)}>Добавить рецепт</button>
					{#if own}<button class="btn btn-secondary" type="button" onclick={() => (inviting = true)}>Пригласить</button>{/if}
				{/if}
			</div>
		{/if}
		{#if data.items.length}
			{#if inside}<p class="muted">Голосуйте за то, что хочется приготовить: самое желанное поднимается вверх. Голоса видны только на этой доске.</p>{/if}
			<div class="grid">
				{#each data.items as item (item.id)}
					<div class="board-item">
						<RecipeCard card={item.card} counts={false} />
						<div class="row">
							{#if inside}
								<form method="post" action="?/vote">
									<input type="hidden" name="item" value={item.id} />
									<input type="hidden" name="on" value={item.voted ? '' : '1'} />
									<button class={['like-chip', item.voted && 'voted']} type="submit" aria-pressed={item.voted}>Хочу это <strong>{item.votes}</strong></button>
								</form>
							{:else if item.votes}
								<span class="chip">Хотят: {item.votes}</span>
							{/if}
							{#if item.added_by}<span class="muted board-by">@{item.added_by.handle}</span>{/if}
							{#if item.can_remove}
								<form method="post" action="?/remove"><input type="hidden" name="item" value={item.id} /><button class="link-btn muted" type="submit" aria-label="Убрать с доски: {item.card.title}">Убрать</button></form>
							{/if}
						</div>
					</div>
				{/each}
			</div>
		{:else}
			<p class="muted">{inside ? 'Рецептов пока нет. Добавьте первый отсюда или со страницы рецепта.' : 'Рецептов пока нет.'}</p>
		{/if}
		{#if data.unseen}<p class="muted">Ещё {plural(data.unseen, 'рецепт', 'рецепта', 'рецептов')} на доске вам не видно: авторы показывают их не всем.</p>{/if}

		{#if own}
			<details class="card board-settings">
				<summary>Настройки доски</summary>
				<div class="stack">
					<form class="form" method="post" action="?/rename">
						<Field label="Название" name="title" value={data.title} maxlength={60} required />
						<div><button class="btn btn-secondary" type="submit">Переименовать</button></div>
					</form>
					<form method="post" action="?/open">
						<input type="hidden" name="on" value={data.open ? '' : '1'} />
						<p>{data.open ? 'Доску видно в вашем профиле вместе с числом участников. Кто именно на ней, посторонним не показывается.' : 'Доску видят только участники.'}</p>
						<button class="btn btn-secondary" type="submit">{data.open ? 'Скрыть от посторонних' : 'Открыть для всех'}</button>
					</form>
					{#if data.link}
						<form method="post" action="?/unlink">
							<p>Ссылка-приглашение работает: по ней может вступить любой, у кого она есть.</p>
							<button class="btn btn-secondary" type="submit">Закрыть ссылку</button>
						</form>
					{/if}
					{#if others.length}
						<div>
							<h2>Участники</h2>
							<ul class="people-list">
								{#each others as { person, waiting } (person.id)}
									<li class="invite-row">
										<a class="person" href="/u/{person.handle}"><Avatar face={person} size={36} /><span><strong>{person.name}</strong><span class="muted">@{person.handle}{waiting ? ' · ждём ответа' : ''}</span></span></a>
										<form method="post" action="?/exclude"><input type="hidden" name="handle" value={person.handle} /><button class="btn btn-secondary" type="submit">{waiting ? 'Отозвать' : 'Исключить'}</button></form>
									</li>
								{/each}
							</ul>
							<p class="muted">Рецепты исключённого человека остаются на доске, а ссылка-приглашение закрывается.</p>
						</div>
					{/if}
					<form class="form danger-zone" method="post" action="?/delete">
						<Check name="confirm">Удалить доску со всеми голосами безвозвратно. Сами рецепты останутся на сайте</Check>
						<div><button class="btn btn-danger" type="submit">Удалить доску</button></div>
					</form>
				</div>
			</details>
		{:else if inside}
			<form method="post" action="?/leave"><button class="link-btn muted" type="submit">Покинуть доску</button></form>
		{/if}
	{/if}
	{#if inviting}<InviteDialog bind:open={inviting} board={data.id} />{/if}
	<RecipePicker bind:open={picking} chosen={add} taken={data.items.map((item) => item.card.slug)} title="Добавить рецепт" there="уже на доске" />
</main>
