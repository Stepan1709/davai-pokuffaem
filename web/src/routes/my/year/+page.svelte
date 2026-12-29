<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import Notice from '#lib/components/Notice.svelte';
	import YearStory from '#lib/components/YearStory.svelte';
	import { slides } from '#lib/year.js';
	import { drawYear } from '#lib/yearPicture.js';

	let { data, form } = $props();
	const link = $derived(data.shared ? `${page.url.origin}/year/${data.shared}` : '');
	const words = $derived(`Мой год у плиты ${data.year}`);
	let live = $state(false);
	let sends = $state(false);
	let copied = $state(false);
	let problem = $state('');
	onMount(() => {
		live = true;
		sends = !!navigator.canShare?.({ files: [new File([], 'year.png', { type: 'image/png' })] });
	});

	async function copy() {
		problem = '';
		try {
			await navigator.clipboard.writeText(link);
			copied = true;
			setTimeout(() => (copied = false), 2500);
		} catch {
			problem = 'Не удалось скопировать. Выделите ссылку и скопируйте её сами.';
		}
	}

	async function picture(send: boolean) {
		problem = '';
		try {
			const image = await drawYear(data.summary, data.year, data.person.name, page.url.host);
			const file = new File([image], `god-u-plity-${data.year}.png`, { type: 'image/png' });
			if (send) return await navigator.share({ files: [file] });
			const address = URL.createObjectURL(file);
			Object.assign(document.createElement('a'), { href: address, download: file.name }).click();
			setTimeout(() => URL.revokeObjectURL(address), 10_000);
		} catch (cause) {
			// The person closed the list of apps.
			if ((cause as Error).name !== 'AbortError') problem = 'Не удалось сделать картинку. Попробуйте ещё раз.';
		}
	}
</script>

<svelte:head><title>Год у плиты {data.year} — Давай покуфаем</title></svelte:head>

<main class="container year-page">
	<h1 class="sr-only">Год у плиты {data.year}</h1>
	{#if data.years.length > 1}
		<nav class="feed-tabs" aria-label="Годы">
			{#each data.years as year (year)}<a href="?year={year}" aria-current={year === data.year ? 'page' : undefined}>{year}</a>{/each}
		</nav>
	{/if}
	{#key data.year}
		<YearStory slides={slides(data.summary, data.year)}>
			{#snippet last()}
				<p class="year-label">Поделиться</p>
				<h2 class="long">Покажите свой год</h2>
				{#if form?.error}<Notice>{form.error}</Notice>{/if}
				{#if problem}<Notice>{problem}</Notice>{/if}
				{#if live && data.summary.dishes}
					<div class="row">
						{#if sends}<button class="btn" type="button" onclick={() => picture(true)}>Отправить картинку</button>{/if}
						<button class="btn {sends ? 'btn-secondary' : ''}" type="button" onclick={() => picture(false)}>Скачать картинку</button>
					</div>
				{/if}
				{#if data.shared}
					<p class="year-text">Итоги открыты всем, у кого есть ссылка:</p>
					<input class="year-link" readonly value={link} aria-label="Ссылка на итоги" onfocus={(event) => event.currentTarget.select()} />
					<div class="row">
						{#if live}<button class="btn" type="button" onclick={copy}>{copied ? 'Скопировано' : 'Скопировать ссылку'}</button>{/if}
						<a class="btn btn-secondary" target="_blank" rel="noopener" href="https://vk.com/share.php?url={encodeURIComponent(link)}&title={encodeURIComponent(words)}">ВКонтакте</a>
						<a class="btn btn-secondary" target="_blank" rel="noopener" href="https://t.me/share/url?url={encodeURIComponent(link)}&text={encodeURIComponent(words)}">Telegram</a>
					</div>
					<form method="post" action="?/unshare&year={data.year}"><input type="hidden" name="year" value={data.year} /><button class="link-btn" type="submit">Закрыть доступ по ссылке</button></form>
				{:else}
					<p class="year-text">Сейчас итоги видите только вы. По ссылке их сможет открыть любой, доступ можно закрыть в любой момент.</p>
					<form method="post" action="?/share&year={data.year}"><input type="hidden" name="year" value={data.year} /><button class="btn" type="submit">Создать ссылку</button></form>
				{/if}
				{#if data.goal_year > data.year}<p class="year-note">А дальше? <a href="/my/goal">Поставить цель на {data.goal_year} год</a></p>{/if}
			{/snippet}
		</YearStory>
	{/key}
</main>
