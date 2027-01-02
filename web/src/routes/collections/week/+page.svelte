<script lang="ts">
	import Shelf from '#lib/components/Shelf.svelte';

	let { data } = $props();
</script>

<svelte:head><title>{data.heading} — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>{data.heading}</h1></div>
	{#each data.views as view (view.id + ':' + view.day)}
		<Shelf {view} slots={data.slots} today={data.today} />
	{:else}
		<p class="muted">Подборки ещё собираются.</p>
	{/each}
	<p><a href="/my/plan">Составить свой план на неделю</a></p>
	<p><a href="/collections">Все подборки</a></p>
</main>
