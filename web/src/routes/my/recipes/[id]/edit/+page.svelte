<script lang="ts">
	import RecipeForm from '#lib/components/RecipeForm.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import type { EditorData } from '#lib/editor.js';

	let { data, form } = $props();
	// A refused form comes back with what was typed and the errors: the form starts over from it.
	const ctx = $derived((form?.values ? { ...data, ...form } : data) as EditorData);
</script>

<svelte:head><title>Рецепт — Давай покуфаем</title></svelte:head>

<main class="container">
	<p><a href="/my/recipes">← Мои рецепты</a></p>
	<h1>{ctx.values.title || 'Новый рецепт'}</h1>
	{#if data.saved && !form}<Notice kind="ok">Черновик сохранён.</Notice>{/if}
	{#if data.photo_failed}<Notice>Текст сохранён, но фото не загрузились: хранилище недоступно. Выберите файлы ещё раз позже.</Notice>{/if}
	{#if data.note}<Notice>Рецепт возвращён. Причина: {data.note}</Notice>{/if}
	{#if form?.error && !form?.values}<Notice>{form.error}</Notice>{/if}
	{#key form}<RecipeForm {ctx} />{/key}
</main>
