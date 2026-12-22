<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';

	let { data } = $props();
</script>

<svelte:head><title>Заявки на подписку — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<div class="page-head"><h1>Заявки на подписку</h1></div>
	{#if data.people.length}
		<ul class="people">
			{#each data.people as person (person.id)}
				<li>
					<a class="person" href="/u/{person.handle}">
						<Avatar face={person} size={48} />
						<span><strong>{person.name}</strong><span class="muted">@{person.handle}</span></span>
					</a>
					<div class="row request-actions">
						<form method="post" action="?/accept">
							<input type="hidden" name="handle" value={person.handle} />
							<button class="btn" type="submit">Принять</button>
						</form>
						<form method="post" action="?/decline">
							<input type="hidden" name="handle" value={person.handle} />
							<button class="btn btn-secondary" type="submit">Отклонить</button>
						</form>
					</div>
				</li>
			{/each}
		</ul>
	{:else}
		<p class="muted">Новых заявок нет.</p>
	{/if}
</main>
