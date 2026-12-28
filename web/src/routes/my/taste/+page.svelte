<script lang="ts">
	import { enhance } from '$app/forms';
	import Notice from '#lib/components/Notice.svelte';
	import ProductPicker from '#lib/components/ProductPicker.svelte';
	import { missing, next } from '#lib/match.js';
	import type { Option } from './+page.server.js';

	let { data, form } = $props();
	const errors = $derived((form?.errors ?? {}) as Record<string, string>);
	const WORDS: Record<string, string> = { '1': 'люблю', '-1': 'не люблю', '0': 'не отмечено' };

	// What is marked here; it starts from what is saved and goes over the page when saved anew.
	const saved = () => ({
		cuisine: Object.fromEntries(data.cuisines.map((one) => [one.id, one.mark])),
		kind: Object.fromEntries(data.kinds.map((one) => [one.id, one.mark])),
		likes: data.likes,
		dislikes: data.dislikes
	});
	let marks = $state(saved());
	const add = (list: 'likes' | 'dislikes', product: string) => {
		// A product is in one list only: the last word counts.
		const other = list === 'likes' ? 'dislikes' : 'likes';
		marks[other] = marks[other].filter((one) => one !== product);
		if (!marks[list].includes(product)) marks[list] = [...marks[list], product];
	};
	/** Sent without a reload; what was marked stays when the server finds a mistake. */
	function alive(node: HTMLFormElement) {
		const enhanced = enhance(node, () => async ({ result, update }) => {
			await update({ reset: false });
			if (result.type !== 'failure') marks = saved();
		});
		return () => enhanced.destroy();
	}
	const drop = (list: 'likes' | 'dislikes', product: string) => (marks[list] = marks[list].filter((one) => one !== product));
</script>

<svelte:head><title>Мой вкус — Давай покуфаем</title></svelte:head>

{#snippet chip(name: 'cuisine' | 'kind', one: Option, mark: number)}
	<button type="button" class={['taste-chip', mark === 1 && 'yes', mark === -1 && 'no']} onclick={() => (marks[name][one.id] = next(mark))} aria-label="{one.name}: {WORDS[mark]}">
		<span aria-hidden="true">{mark === 1 ? '♥' : mark === -1 ? '✕' : '＋'}</span> {one.name}
	</button>
	{#if mark}<input type="hidden" name="{name}_{one.id}" value={mark} />{/if}
{/snippet}

{#snippet group(title: string, name: 'cuisine' | 'kind', options: Option[])}
	<fieldset class="taste-group">
		<legend><h2>{title}</h2></legend>
		<div class="taste-chips">
			{#each options as one (one.id)}{@render chip(name, one, marks[name][one.id])}{/each}
		</div>
	</fieldset>
{/snippet}

<main class="container">
	<div class="card stack" style="max-width: 46rem; margin-inline: auto">
		<h1>Мой вкус</h1>
		<p>От этого зависит процент «Подойдёт вам» на рецептах и вкладка «Для вас». Видите только вы.</p>
		{#if data.saved && !form}<Notice kind="ok">Сохранили. Проценты уже пересчитаны.</Notice>{/if}
		{#if form?.error}<Notice>{form.error}</Notice>{/if}
		{#if data.left}
			<p><strong>{missing(data.left)}</strong> или выберите что-нибудь ниже: каждая отметка считается.</p>
		{:else}
			<p class="muted">Учитываем: {data.marks} отметок: что вы готовили, сохраняли, лайкали и выбрали здесь.</p>
		{/if}
		{#if data.noticed.length}<p>Сами заметили, что вам близко: {data.noticed.join(', ')}.</p>{/if}

		<form method="post" class="stack" {@attach alive}>
			<p class="muted">Нажмите один раз, если любите, второй раз, если нет, третий раз, чтобы убрать отметку.</p>
			{@render group('Кухни', 'cuisine', data.cuisines)}
			{@render group('Блюда', 'kind', data.kinds)}
			<div>
				<ProductPicker label="Люблю эти продукты" name="likes" items={marks.likes} onpick={(product) => add('likes', product)} onremove={(product) => drop('likes', product)} />
				{#if errors.likes}<p class="field-error">{errors.likes}</p>{/if}
			</div>
			<div>
				<ProductPicker label="Не люблю эти продукты" name="dislikes" items={marks.dislikes} onpick={(product) => add('dislikes', product)} onremove={(product) => drop('dislikes', product)} />
				{#if errors.dislikes}<p class="field-error">{errors.dislikes}</p>{/if}
			</div>
			<p class="muted">Аллергии и непереносимость отмечайте в <a href="/profile">анкете</a>: такие рецепты получают 0%.</p>
			<div><button class="btn" type="submit">Сохранить</button></div>
		</form>
	</div>
</main>
