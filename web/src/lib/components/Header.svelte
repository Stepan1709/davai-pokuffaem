<script lang="ts">
	import type { Session } from '#lib/types.js';
	import type { Theme } from '#lib/theme.js';
	import { section } from '#lib/sections.js';
	import { afterNavigate } from '$app/navigation';
	import Avatar from './Avatar.svelte';
	import Bell from './Bell.svelte';
	import ThemeToggle from './ThemeToggle.svelte';

	let { session, theme, path }: { session: Session; theme: Theme; path: string } = $props();
	const user = $derived(session.user);

	const SECTIONS = [
		['/feed', 'Лента'],
		['/catalog', 'Каталог'],
		['/collections', 'Подборки'],
		['/challenges', 'Челленджи'],
		['/people', 'Люди']
	];
	const here = $derived(section(path, user?.face.handle));

	// The menus are <details>, so they open without scripts too; with them they close
	// after a choice, on a click elsewhere and on Escape. On a phone the sections of the
	// site go into their own menu, so that the header keeps to one line.
	let open = $state(false);
	let menu: HTMLDetailsElement | undefined = $state();
	let sectionsOpen = $state(false);
	let sections: HTMLDetailsElement | undefined = $state();

	afterNavigate(() => {
		open = false;
		sectionsOpen = false;
	});

	function outside(event: MouseEvent) {
		const target = event.target as Node;
		if (open && menu && !menu.contains(target)) open = false;
		if (sectionsOpen && sections && !sections.contains(target)) sectionsOpen = false;
	}

	function escape(event: KeyboardEvent) {
		if (event.key !== 'Escape') return;
		if (open) {
			open = false;
			menu?.querySelector('summary')?.focus();
		}
		if (sectionsOpen) {
			sectionsOpen = false;
			sections?.querySelector('summary')?.focus();
		}
	}

	function chosen(event: MouseEvent) {
		if ((event.target as Element).closest('a')) {
			open = false;
			sectionsOpen = false;
		}
	}
</script>

<svelte:window onclick={outside} onkeydown={escape} />

<header class="header">
	<div class="container">
		<a class="logo" href="/">
			<svg viewBox="0 0 100 100" aria-hidden="true">
				<path d="M50 27C61 17 83 21 85 45C87 69 72 91 58 91C54 91 52 89 50 89C48 89 46 91 42 91C28 91 13 69 15 45C17 21 39 17 50 27Z" fill="var(--accent)" />
				<path d="M50 27C50 19 52 13 57 8" stroke="var(--heading)" stroke-width="5" fill="none" stroke-linecap="round" />
				<path d="M55 15C63 6 76 9 78 13C71 19 61 19 55 15Z" fill="var(--ok)" />
			</svg>
			Давай покуфаем!
		</a>
		<nav class="nav" aria-label="Основное меню">
			{#snippet links()}
				{#each SECTIONS as [href, name] (href)}
					<a {href} aria-current={here !== href ? undefined : path.split('?')[0] === href ? 'page' : 'true'}>{name}</a>
				{/each}
			{/snippet}
			<span class="nav-links">{@render links()}</span>
			<details class="menu sections-menu" bind:this={sections} bind:open={sectionsOpen}>
				<summary aria-label="Разделы">
					<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
				</summary>
				<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
				<div class="menu-list" onclick={chosen}>
					{@render links()}
					{#if !user}<hr /><a href="/auth/register">Регистрация</a>{/if}
				</div>
			</details>
			{#if user}
				{#if user.confirmed}<Bell unread={user.unread} />{/if}
				<details class="menu ym-hide-content" bind:this={menu} bind:open>
					<summary aria-current={here === '/profile' ? 'true' : undefined}>
						<Avatar face={user.face} size={28} />
						<span class="menu-label">Профиль</span>
					</summary>
					<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
					<div class="menu-list" onclick={chosen}>
						<a href="/u/{user.face.handle}">Моя страница</a>
						{#if user.year.season}<a href="/my/year">Итоги {user.year.season} года</a>{/if}
						<a href="/my/recipes">Мои рецепты</a>
						<a href="/my/boards">Доски</a>
						<a href="/my/plan">Мой план на неделю</a>
						<a href="/my/shopping">Список покупок</a>
						<a href="/my/together">Готовим вместе</a>
						<a href="/my/goal">Цель на год</a>
						<a href="/favorites">Избранное</a>
						<a href="/my/notifications">Уведомления{#if user.unread} ({user.unread}){/if}</a>
						<a href="/my/stats">Статистика</a>
						<a href="/settings">Настройки</a>
						<a href="/my/top">Мой топ блюд</a>
						<a href="/my/taste">Мой вкус</a>
						<a href="/profile">Анкета</a>
						<a href="/ingredients/propose">Предложить продукт</a>
						{#if user.role !== 'user'}<hr />{/if}
						{#if user.role === 'editor' || user.role === 'admin'}<a href="/admin/collections">Редактор подборок</a>{/if}
						{#if user.role === 'moderator' || user.role === 'admin'}<a href="/admin/moderation">Модерация</a>{/if}
						{#if user.role === 'admin'}<a href="/admin">Админка</a>{/if}
						<hr />
						<form method="post" action="/logout"><button type="submit">Выйти</button></form>
					</div>
				</details>
			{:else}
				<a class="btn btn-secondary" href="/auth/login">Войти</a>
				<a class="btn nav-register" href="/auth/register">Регистрация</a>
			{/if}
			<ThemeToggle {theme} back={path} />
		</nav>
	</div>
</header>
