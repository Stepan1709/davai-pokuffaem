<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const KINDS = { recipe: 'Рецепт', post: 'Пост', profile: 'Профиль', comment: 'Комментарий', snap: 'Фото блюда' };
	const BACK = { recipe: 'Вернуть рецепт', post: 'Вернуть пост', profile: 'Вернуть профиль', comment: 'Вернуть комментарий', snap: 'Вернуть фото' };
</script>

<svelte:head><title>Модерация — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<h1>Модерация</h1>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	<p class="muted">Рецепты и посты публикуются сразу после стоп-фильтра. Здесь то, что скрыто по жалобам читателей.</p>
	<h2>Скрыто по жалобам</h2>
	<ul class="list">
		{#each data.reported as item (item.target_type + item.target_id)}
			<li class="stack">
				<div>
					<span class="chip">{KINDS[item.target_type]}</span>
					{#if item.link}<a href={item.link}><strong>{item.title || 'Без названия'}</strong></a>{:else}<strong>{item.title || 'Без названия'}</strong>{/if}
					<span class="muted">· жалоб: {item.reasons.length}</span>
				</div>
				<ul>{#each item.reasons as reason, i (i)}<li>{reason}</li>{/each}</ul>
				<div class="row">
					<form method="post" action="?/restore">
						<input type="hidden" name="type" value={item.target_type} /><input type="hidden" name="id" value={item.target_id} />
						<button class="btn" type="submit">{BACK[item.target_type]}</button>
					</form>
					<form method="post" action="?/keep">
						<input type="hidden" name="type" value={item.target_type} /><input type="hidden" name="id" value={item.target_id} />
						<button class="btn btn-secondary" type="submit">Оставить скрытым</button>
					</form>
				</div>
			</li>
		{:else}
			<li class="muted">Жалоб нет.</li>
		{/each}
	</ul>
</main>
