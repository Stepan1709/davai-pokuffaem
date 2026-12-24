<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Field from '#lib/components/Field.svelte';
	import Medal from '#lib/components/Medal.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { dayName, plural } from '#lib/format.js';

	let { data, form } = $props();
	const draft = $derived((form?.draft ?? data.draft) as typeof data.draft);
	const error = $derived(form?.error ?? data.error);
	let sure = $state<number | null>(null);
</script>

<svelte:head><title>Челленджи: админка — Давай покуфаем</title></svelte:head>

{#snippet boxes(title: string, name: 'tags' | 'cuisines' | 'dish_types')}
	<fieldset class="boxes">
		<legend>{title}</legend>
		{#each data.choices[name] as [code, label] (code)}
			<label class="check"><input type="checkbox" {name} value={code} checked={draft[name].includes(code)} /><span>{label}</span></label>
		{/each}
	</fieldset>
{/snippet}

<main class="container">
	<Back />
	<div class="stack">
		<h1>Челленджи</h1>
		<p class="muted">Пост с фото и подходящим рецептом засчитывается сам. Рецепт подходит, если выполнены все заданные условия; пустое условие не проверяется.</p>
		{#key draft}
			<form class="card form" method="post" action="?/save">
				<input type="hidden" name="id" value={draft.id ?? ''} />
				<Field label="Название" name="title" value={draft.title} maxlength={100} required />
				<Field label="Описание" name="description" as="textarea" value={draft.description} maxlength={1000} />
				<div class="filters filters-bottom">
					<Field label="Первый день" name="starts" type="date" value={draft.starts} required />
					<Field label="Последний день" name="ends" type="date" value={draft.ends} required />
					<Field label="Цель" name="goal" as="select" value={draft.goal} options={Object.entries(data.goals)} />
					<Field label="Сколько блюд" name="target" type="number" value={draft.target} required />
				</div>
				<fieldset class="boxes medals">
					<legend>Значок</legend>
					{#each Object.entries(data.badges) as [code, label] (code)}
						<label title={label}><input type="radio" name="badge" value={code} checked={draft.badge === code} aria-label={label} /><Medal badge={code} size={44} /></label>
					{/each}
				</fieldset>
				<Field label="Продукты в рецепте" name="mode" as="select" value={draft.mode} options={Object.entries(data.modes)} />
				<Field label="Список продуктов: по одному на строку" name="products" as="textarea" rows={3} value={draft.products} hint="Названия из справочника. Разновидности продукта считаются вместе с ним." />
				{@render boxes('Виды продуктов (добавляются к списку)', 'tags')}
				{@render boxes('Кухня рецепта', 'cuisines')}
				{@render boxes('Тип блюда', 'dish_types')}
				<Field label="Слова в названии рецепта через запятую" name="words" value={draft.words} hint="Хватит части слова: «блин» найдёт и блины, и блинчики." />
				{#if error}<Notice>{error}</Notice>{/if}
				<div class="row"><button class="btn" type="submit">{draft.id ? 'Сохранить изменения' : 'Создать челлендж'}</button>{#if draft.id}<a class="btn btn-secondary" href="/admin/challenges">Новый</a>{/if}</div>
			</form>
		{/key}

		<h2>Календарь</h2>
		<ul class="list">
			{#each data.planned as item (item.id)}
				<li class="row" style="justify-content: space-between; align-items: center">
					<span class="row" style="align-items: center">
						<Medal badge={item.badge} size={32} />
						<span>
							<a href="/challenges/{item.id}"><strong>{item.title}</strong></a> · {dayName(item.starts)} – {dayName(item.ends)}<br />
							<small class="muted">участвуют: {item.people} · {#if item.recipes}подходит {plural(item.recipes, 'рецепт', 'рецепта', 'рецептов')}{:else}<span class="field-error">нет подходящих рецептов</span>{/if}{#if item.settled} · итоги подведены{/if}</small>
						</span>
					</span>
					<span class="row">
						{#if sure === item.id}
							<span>{item.people ? 'Участники потеряют результаты и значки. Удалить?' : 'Удалить?'}</span>
							<form method="post" action="?/remove"><input type="hidden" name="id" value={item.id} /><button class="btn btn-danger" type="submit">Да, удалить</button></form>
							<button class="btn btn-secondary" type="button" onclick={() => (sure = null)}>Нет</button>
						{:else}
							{#if !item.settled}<a class="btn btn-secondary" href="/admin/challenges?edit={item.id}">Править</a>{/if}
							<button class="btn btn-secondary" type="button" onclick={() => (sure = item.id)}>Удалить</button>
						{/if}
					</span>
				</li>
			{:else}
				<li class="muted">Челленджей пока нет.</li>
			{/each}
		</ul>
	</div>
</main>
