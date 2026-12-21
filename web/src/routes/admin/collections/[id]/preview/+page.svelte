<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Shelf from '#lib/components/Shelf.svelte';

	let { data } = $props();
</script>

<svelte:head><title>Предпросмотр — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back href="/admin/collections" label="Редактор подборок" />
	<h1>Предпросмотр</h1>
	{#each data.views as view (view.id)}<Shelf {view} slots={data.slots} today={data.today} />{/each}
</main>
