<script lang="ts">
	import { dayName } from '#lib/format.js';

	let { data } = $props();
</script>

<svelte:head><title>Подборки — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head section-head"><h1>Подборки</h1></div>
	<p><a class="btn" href="/collections/week">Меню на неделю</a></p>
	<ul class="list" style="margin-top: 1.5rem">
		{#each data.collections as item (item.id)}
			<li><a href="/collections/{item.id}">{item.title}</a>{#if item.day} <span class="muted">· {dayName(item.day)}</span>{/if}</li>
		{:else}
			<li class="muted">Праздничных подборок пока нет.</li>
		{/each}
	</ul>
</main>
