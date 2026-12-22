<script lang="ts">
	import Avatar from './Avatar.svelte';
	import type { FollowList } from '#lib/server/follows.js';

	let { data }: { data: FollowList } = $props();
	const title = $derived(data.which === 'followers' ? 'Подписчики' : 'Подписки');
</script>

<svelte:head><title>{title} @{data.person.handle} — Давай покуфаем</title></svelte:head>

<main class="container stack">
	<p><a href="/u/{data.person.handle}">← {data.person.name}</a></p>
	<div class="page-head"><h1>{title}</h1></div>
	{#if !data.open}
		<p class="muted">Профиль закрыт: списки видят только подписчики, которых принял автор.</p>
	{:else if data.people.length}
		<ul class="people">
			{#each data.people as person (person.id)}
				<li>
					<a class="person" href="/u/{person.handle}">
						<Avatar face={person} size={48} />
						<span><strong>{person.name}</strong><span class="muted">@{person.handle}</span></span>
					</a>
					{#if data.own && data.which === 'followers'}
						<form method="post" action="?/remove">
							<input type="hidden" name="handle" value={person.handle} />
							<button class="link-button" type="submit">Убрать из подписчиков</button>
						</form>
					{/if}
				</li>
			{/each}
		</ul>
	{:else}
		<p class="muted">{data.which === 'followers' ? 'Пока никто не подписался.' : 'Пока ни на кого не подписан.'}</p>
	{/if}
</main>
