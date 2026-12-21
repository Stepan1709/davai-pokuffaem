<script lang="ts">
	import { when } from '#lib/format.js';

	let { data } = $props();
</script>

<svelte:head><title>Уведомления — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>Уведомления</h1></div>
	<ul class="list">
		{#each data.rows as row (row.id)}
			<li class={{ unread: !row.read_at }}>
				<p style="margin: 0 0 0.3rem">{row.text}</p>
				<div class="meta">
					{#if row.link}<a href={row.link}>Открыть</a>{/if}
					<span>{when(row.created_at)}</span>
				</div>
			</li>
		{:else}
			<li class="muted">Уведомлений нет.</li>
		{/each}
	</ul>
</main>
