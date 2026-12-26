<script lang="ts">
	import { goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { onMount } from 'svelte';
	import Avatar from '#lib/components/Avatar.svelte';
	import Field from '#lib/components/Field.svelte';
	import type { Face } from '#lib/types.js';

	let { data } = $props();

	// With scripts the list follows the typing, after a short pause; without them the button sends.
	let live = $state(false);
	onMount(() => (live = true));
	let timer: ReturnType<typeof setTimeout> | undefined;
	function search(query: string, delay: number) {
		clearTimeout(timer);
		timer = setTimeout(() => {
			const q = query.trim();
			const target = q ? `/people?${new URLSearchParams({ q })}` : '/people';
			if (target !== page.url.pathname + page.url.search) goto(target, { replace: true, reset: false });
		}, delay);
	}
	const busy = $derived(navigating.to?.url.pathname === '/people');
</script>

<svelte:head><title>Люди — Давай покуфаем</title></svelte:head>

{#snippet list(people: Face[])}
	<ul class="people-list">
		{#each people as person (person.id)}
			<li>
				<a class="person" href="/u/{person.handle}">
					<Avatar face={person} size={44} />
					<span><strong>{person.name}</strong><span class="muted">@{person.handle}</span></span>
				</a>
			</li>
		{/each}
	</ul>
{/snippet}

<main class="container stack">
	<div class="page-head section-head"><h1>Люди</h1></div>
	<form class="card form" method="get" action="/people"
		oninput={(event) => search((event.target as HTMLInputElement).value, 300)}
		onsubmit={(event) => { event.preventDefault(); search((event.currentTarget.elements.namedItem('q') as HTMLInputElement).value, 0); }}>
		<div class="catalog-search">
			<Field label="Ник или имя" name="q" value={data.q} maxlength={50} autocomplete="off" />
			{#if !live}<button class="btn" type="submit">Найти</button>{/if}
		</div>
	</form>

	<section class="card people-results" aria-live="polite" aria-busy={busy}>
		{#if data.q}
			<h2>{busy ? 'Ищем…' : data.people.length ? `Нашлось: ${data.people.length}` : 'Никого не нашли'}</h2>
			{#if data.people.length}{@render list(data.people)}{:else}<p class="muted">Проверьте ник или попробуйте часть имени.</p>{/if}
		{:else if data.suggested.length}
			<h2>Кого почитать</h2>
			{@render list(data.suggested)}
		{:else}
			<p class="muted">Предложить пока некого: вы читаете всех, кто пишет. Найдите человека по нику или имени.</p>
		{/if}
	</section>
</main>
