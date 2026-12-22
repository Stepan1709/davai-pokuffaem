<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Field from '#lib/components/Field.svelte';

	let { data } = $props();
</script>

<svelte:head><title>Люди — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<div class="page-head"><h1>Люди</h1></div>
	<form class="card form" method="get" action="/people">
		<div class="catalog-search">
			<Field label="Ник или имя" name="q" value={data.q} maxlength={50} />
			<button class="btn" type="submit">Найти</button>
		</div>
	</form>
	{#snippet list(people: typeof data.people)}
		<ul class="people">
			{#each people as person (person.id)}
				<li>
					<a class="person" href="/u/{person.handle}">
						<Avatar face={person} size={48} />
						<span><strong>{person.name}</strong><span class="muted">@{person.handle}</span></span>
					</a>
				</li>
			{/each}
		</ul>
	{/snippet}
	{#if data.people.length}
		{@render list(data.people)}
	{:else if data.q}
		<p class="muted">Никого не нашли.</p>
	{:else if data.suggested.length}
		<h2>Кого почитать</h2>
		{@render list(data.suggested)}
	{:else}
		<p class="muted">Предложить пока некого: вы читаете всех, кто пишет. Найдите человека по нику или имени.</p>
	{/if}
</main>
