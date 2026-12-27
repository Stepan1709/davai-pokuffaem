<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import { when } from '#lib/format.js';

	let { data } = $props();
</script>

<svelte:head><title>Уведомления — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>Уведомления</h1></div>
	<ul class="list">
		{#each data.rows as row (row.id)}
			<li class={['notice', { unread: !row.read }]}>
				{#if row.actor}<a href="/u/{row.actor.handle}" aria-label={row.actor.name}><Avatar face={row.actor} size={40} /></a>{/if}
				<div>
				<p style="margin: 0 0 0.3rem">{row.text}</p>
				<div class="meta">
					{#if row.link}<a href={row.link}>Открыть</a>{/if}
					<span>{when(row.created_at)}</span>
				</div>
				</div>
			</li>
		{:else}
			<li class="muted">Уведомлений нет.</li>
		{/each}
	</ul>
</main>
