<script lang="ts">
	import { page } from '$app/state';
	import Still from '#lib/art/Still.svelte';
	import { notFound } from '#lib/errors.js';

	const messages: Record<number, string> = {
		403: 'Недостаточно прав для этой страницы.',
		503: 'Сервис временно недоступен. Попробуйте чуть позже.'
	};
</script>

<svelte:head><title>Ошибка {page.status} — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="error-page">
		<div><Still variant="corner" /></div>
		<div>
			<h1>{page.status}</h1>
			<p>{page.status === 404 ? notFound(page.url.pathname) : (messages[page.status] ?? page.error?.message ?? 'Что-то пошло не так.')}</p>
			<a class="btn" href="/">На главную</a>
		</div>
	</div>
</main>
