<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import { when } from '#lib/format.js';

	let { data } = $props();
</script>

<svelte:head><title>Журнал изменений — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<h1>Журнал изменений</h1>
	<div class="table-wrap">
		<table class="table">
			<thead><tr><th>Когда</th><th>Кто</th><th>Что</th><th>Над чем</th><th>Подробности</th></tr></thead>
			<tbody>
				{#each data.entries as [created, actor, action, target, details], i (i)}
					<tr>
						<td>{when(created)}</td><td>{actor ?? 'система'}</td><td>{action}</td><td>{target}</td>
						<td class="muted" style="overflow-wrap: anywhere">{JSON.stringify(details)}</td>
					</tr>
				{:else}
					<tr><td colspan="5" class="muted">Записей нет.</td></tr>
				{/each}
			</tbody>
		</table>
	</div>
</main>
