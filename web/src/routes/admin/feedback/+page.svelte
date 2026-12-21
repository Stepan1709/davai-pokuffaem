<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import { when } from '#lib/format.js';

	let { data } = $props();
</script>

<svelte:head><title>Обратная связь — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="page-head row" style="justify-content: space-between; align-items: center">
		<h1 style="margin: 0">Сообщения</h1>
		<a class="btn btn-secondary" href="/admin/feedback/export.csv" data-sveltekit-reload>Выгрузить все в файл</a>
	</div>
	<ul class="list">
		{#each data.messages as [message, email] (message.id)}
			<li>
				<small class="muted">{when(message.created_at)} · {email ?? 'гость'}</small>
				<p class="text" style="margin: 0.3rem 0 0">{message.text}</p>
			</li>
		{:else}
			<li class="muted">Сообщений нет.</li>
		{/each}
	</ul>
</main>
