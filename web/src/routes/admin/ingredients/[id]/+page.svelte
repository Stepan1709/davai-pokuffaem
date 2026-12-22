<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Check from '#lib/components/Check.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const values = $derived((form?.values ?? data.values) as typeof data.values);
	const errors = $derived((form?.errors ?? data.errors) as Record<string, string>);
</script>

<svelte:head><title>Продукт — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back href="/admin/ingredients" label="Продукты" />
	<div class="stack" style="max-width: 44rem">
		<h1>{values.name || 'Новый продукт'}</h1>
		{#if data.saved}<Notice kind="ok">Сохранено.</Notice>{/if}
		{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}
		<form class="card form" method="post" action="?/save">
			<Field label="Название" name="name" value={values.name ?? ''} error={errors.name} />
			<Field label="Источник КБЖУ" name="source" as="select" value={values.source ?? ''} options={Object.entries(data.sources)} error={errors.source} />
			<p class="muted">На 100 г. Пустое поле значит «неизвестно».</p>
			<div class="filters">
				{#each data.nutrients as [key, label] (key)}
					<Field {label} name={key} inputmode="decimal" value={String(values[key] ?? '')} error={errors[key]} />
				{/each}
			</div>
			<Field label="Плотность, г/мл (для ложек и стаканов)" name="density" inputmode="decimal" value={values.density ?? ''} error={errors.density} />
			<Field label="Обобщающий продукт (название)" name="parent" value={values.parent ?? ''} error={errors.parent} />
			<Field label="Синонимы, по одному в строке" name="synonyms" as="textarea" rows={4} value={values.synonyms.join('\n')} error={errors.synonyms} />
			<Field label="Безопасные аналоги для тех, кому продукт нельзя (названия из справочника, по одному в строке)" name="alternatives" as="textarea" rows={3} value={(values.alternatives ?? []).join('\n')} error={errors.alternatives} />
			<fieldset class="line">
				<legend>Аллергены и происхождение</legend>
				<div class="filters">
					{#each data.tags as tag (tag.id)}
						<Check name="tags" value={String(tag.id)} checked={values.tag_ids.includes(tag.id)}>{tag.name}</Check>
					{/each}
				</div>
			</fieldset>
			<fieldset class="line">
				<legend>Вес одной единицы, г</legend>
				<div class="filters">
					{#each data.units as unit (unit.id)}
						<Field label={unit.name} name="unit_{unit.id}" inputmode="decimal" value={values.unit_grams[String(unit.id)] ?? ''} />
					{/each}
				</div>
				{#if errors.units}<p class="field-error">{errors.units}</p>{/if}
			</fieldset>
			<Check name="verified" checked={values.verified}>проверен</Check>
			<div><button class="btn" type="submit">Сохранить</button></div>
		</form>
		{#if data.ingredient_id && !values.verified}
			<form method="post" action="?/remove"><button class="btn btn-danger" type="submit">Отклонить и удалить</button></form>
		{/if}
	</div>
</main>
