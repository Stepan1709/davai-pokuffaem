<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Check from '#lib/components/Check.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const report = $derived(form?.report ?? data.report);
	const summary = $derived(form?.summary ?? data.summary);
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Загрузка продуктов — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back href="/admin/ingredients" label="Продукты" />
	<div class="stack" style="max-width: 44rem">
		<h1>Загрузка продуктов из CSV</h1>
		{#if report}
			<Notice kind="ok">{summary}</Notice>
			<ul>{#each report.errors as message, i (i)}<li class="field-error">{message}</li>{/each}</ul>
		{/if}
		{#if error}<Notice>{error}</Notice>{/if}
		<p><a href="/admin/ingredients/import/template.csv" data-sveltekit-reload>Скачать образец</a>. Колонки: {data.columns.join(', ')}.</p>
		<p class="muted">Несколько значений в ячейке разделяются знаком |, вес единицы пишется как tbsp=20. Уже известные продукты не меняются, им только добавляются новые теги.</p>
		<form class="card form" method="post" enctype="multipart/form-data">
			<div class="field"><label for="file">Файл CSV</label><input id="file" name="file" type="file" accept=".csv,text/csv" /></div>
			<Check name="verified">данные и аллергены уже проверены</Check>
			<div><button class="btn" type="submit">Загрузить</button></div>
		</form>
	</div>
</main>
