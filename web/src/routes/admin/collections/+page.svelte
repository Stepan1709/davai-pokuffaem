<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { dayName } from '#lib/format.js';

	let { data, form } = $props();
	const draft = $derived((form?.draft ?? data.draft) as typeof data.draft);
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Редактор подборок — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="stack">
		<h1>Редактор подборок</h1>
		<p class="muted">Сохранённую здесь подборку автосборка не меняет. Удалённая подборка дня соберётся заново. <a href="/admin/drafts">Черновик карточки от ИИ</a></p>
		{#key draft}
			<form class="card form" method="post" action="?/save">
				<input type="hidden" name="id" value={draft.id ?? ''} />
				<div class="filters filters-bottom">
					<Field label="Вид" name="kind" as="select" value={draft.kind} options={Object.entries(data.kinds)} />
					<Field label="Дата (обязательна для подборки дня)" name="day" type="date" value={draft.day} />
					<Field label="Название" name="title" value={draft.title} maxlength={100} />
				</div>
				<datalist id="recipes">{#each data.recipes as [slug, title] (slug)}<option value={slug}>{title}</option>{/each}</datalist>
				<div class="filters filters-bottom">
					{#each Object.entries(data.slots) as [code, name] (code)}
						<div class="field">
							<label for={code}>{name} (для подборки дня)</label>
							<input id={code} name={code} list="recipes" value={String(draft[code as 'breakfast' | 'lunch' | 'dinner' | 'snack'] ?? '')} />
						</div>
					{/each}
				</div>
				<Field label="Рецепты остальных видов: адрес на строку" name="recipes" as="textarea" rows={6} value={draft.recipes} />
				{#if error}<Notice>{error}</Notice>{/if}
				<div><button class="btn" type="submit">Сохранить</button></div>
			</form>
		{/key}

		<h2>Запланированные</h2>
		<ul class="list">
			{#each data.collections as item (item.id)}
				<li class="row" style="justify-content: space-between; align-items: center">
					<span>
						<strong>{data.kinds[item.kind]}</strong>
						{#if item.day}· {dayName(item.day)}{/if}{#if item.title} · {item.title}{/if}
						{#if item.manual}<span class="chip">составлена вручную</span>{/if}
					</span>
					<span class="row">
						<a class="btn btn-secondary" href="/admin/collections?edit={item.id}">Править</a>
						<a class="btn btn-secondary" href="/admin/collections/{item.id}/preview">Предпросмотр</a>
						<form method="post" action="?/remove"><input type="hidden" name="id" value={item.id} /><button class="btn btn-danger" type="submit">Удалить</button></form>
					</span>
				</li>
			{:else}
				<li class="muted">Подборок пока нет.</li>
			{/each}
		</ul>
	</div>
</main>
