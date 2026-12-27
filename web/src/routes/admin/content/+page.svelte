<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Check from '#lib/components/Check.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const coverage = $derived(form?.coverage ?? data.coverage);
	const result = $derived(form?.result ?? data.result);
	const error = $derived(form?.error ?? data.error);
</script>

<svelte:head><title>Наполнение — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="stack">
		<h1>Наполнение</h1>
		<p>Опубликовано рецептов: <strong>{coverage.published}</strong>, из них с полной карточкой: <strong>{coverage.complete}</strong>.</p>

		<div class="card stack">
			<h2>Загрузить рецепты из файла</h2>
			<p><a href="/admin/content/template.csv" data-sveltekit-reload>Скачать пример CSV</a>. Колонки: {data.columns.join(', ')}.</p>
			<p class="muted">
				Ингредиенты и шаги внутри ячейки разделяются знаком | или переносом строки: «Рис=100 г|Соль|Семечки=1 ст. л.?» (без количества — по вкусу, ? — по желанию), «Промойте.|Варите. {'{20}'}» ({'{20}'} — таймер 20 минут). Колонка code необязательна: без неё рецепт опознаётся по названию. Уже загруженная строка пропускается. Обязательные колонки: title, ingredients, steps.
			</p>
			<form class="form" method="post" action="?/import" enctype="multipart/form-data">
				<div class="field"><label for="file">Файл CSV</label><input id="file" type="file" name="file" accept=".csv" /></div>
				<Check name="publish" checked>сразу опубликовать готовые рецепты, без модерации</Check>
				<div><button class="btn" type="submit">Загрузить</button></div>
			</form>
			{#if error}<Notice>{error}</Notice>{/if}
			{#if result}
				<Notice kind="ok">Добавлено: {result.created}. Уже были: {result.skipped}. Ошибок: {result.errors.length}.</Notice>
				<ul>
					{#each result.errors as message, i (i)}<li class="field-error">{message}</li>{/each}
					{#each result.drafts as message, i (i)}<li>{message}</li>{/each}
				</ul>
			{/if}
		</div>

		<div class="grid">
			{#each [['По кухням', coverage.cuisines], ['По типам блюд', coverage.dish_types], ['По ограничениям', coverage.restrictions]] as [heading, rows] (heading)}
				<div class="card">
					<h2>{heading}</h2>
					<table class="table"><tbody>
						{#each rows as [name, count] (name)}<tr><td>{name}</td><td>{count}</td></tr>{/each}
					</tbody></table>
				</div>
			{/each}
		</div>

		<div class="card stack">
			<h2>Неполные карточки</h2>
			<p class="muted">Они не индексируются поисковиками. В подборки не попадают карточки без кухни, типа блюда, полного КБЖУ или шагов; отсутствие фото этому не мешает.</p>
			<ul class="list">
				{#each coverage.incomplete as card, i (i)}
					<li>
						{#if card.slug}<a href="/recipe/{card.slug}/">{card.title}</a>{:else}<a href="/my/recipes">{card.title}</a>{/if}
						<span class="muted">: не хватает {card.lacks.join(', ')}</span>
					</li>
				{:else}
					<li class="muted">Все карточки полные.</li>
				{/each}
			</ul>
		</div>
	</div>
</main>
