<script lang="ts">
	import type { Session } from '#lib/types.js';
	import type { Theme } from '#lib/theme.js';
	import { afterNavigate } from '$app/navigation';
	import Avatar from './Avatar.svelte';
	import Bell from './Bell.svelte';
	import ThemeToggle from './ThemeToggle.svelte';

	let { session, theme, path }: { session: Session; theme: Theme; path: string } = $props();
	const user = $derived(session.user);

	// The menu is a <details>, so it opens without scripts too; with them it closes
	// after a choice, on a click elsewhere and on Escape.
	let open = $state(false);
	let menu: HTMLDetailsElement | undefined = $state();

	afterNavigate(() => (open = false));

	function outside(event: MouseEvent) {
		if (open && menu && !menu.contains(event.target as Node)) open = false;
	}

	function escape(event: KeyboardEvent) {
		if (open && event.key === 'Escape') {
			open = false;
			menu?.querySelector('summary')?.focus();
		}
	}

	function chosen(event: MouseEvent) {
		if ((event.target as Element).closest('a')) open = false;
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
			{#if user}<a href="/feed">Лента</a>{/if}
			<a href="/catalog">Каталог</a>
			<a href="/collections">Подборки</a>
			<a href="/people">Люди</a>
			{#if user}
				{#if user.confirmed}<Bell unread={user.unread} />{/if}
				<details class="menu" bind:this={menu} bind:open>
					<summary>
						<Avatar face={user.face} size={28} />
						<span>Профиль</span>
					</summary>
					<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
					<div class="menu-list" onclick={chosen}>
						<a href="/u/{user.face.handle}">Моя страница</a>
						<a href="/my/recipes">Мои рецепты</a>
						<a href="/favorites">Избранное</a>
						<a href="/my/notifications">Уведомления{#if user.unread} ({user.unread}){/if}</a>
						<a href="/my/stats">Статистика</a>
						<a href="/settings">Настройки</a>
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
				<a class="btn" href="/auth/register">Регистрация</a>
			{/if}
			<ThemeToggle {theme} back={path} />
		</nav>
	</div>
</header>
