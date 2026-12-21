<script lang="ts">
	import Back from '#lib/components/Back.svelte';
	import Check from '#lib/components/Check.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
</script>

<svelte:head><title>Продукты — Давай покуфаем</title></svelte:head>

<main class="container">
	<Back />
	<div class="page-head row" style="justify-content: space-between; align-items: center">
		<h1 style="margin: 0">Продукты</h1>
		<div class="row">
			<a class="btn" href="/admin/ingredients/new">Добавить продукт</a>
			<a class="btn btn-secondary" href="/admin/ingredients/import">Загрузить из файла</a>
		</div>
	</div>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	<form class="card row" method="get" style="align-items: end; margin-bottom: 1rem">
		<div style="flex: 1; min-width: 14rem"><Field label="Название" name="q" value={data.q} /></div>
		<Check name="pending" value="1" checked={data.pending}>только ждущие проверки</Check>
		<button class="btn" type="submit">Найти</button>
	</form>
	<p class="muted">Показаны первые {data.limit}.</p>
	<form method="post" action="?/verify" class="stack">
		<ul class="list">
			{#each data.products as product (product.id)}
				<li class="row" style="align-items: center">
					{#if data.pending}<input type="checkbox" name="ids" value={product.id} aria-label="выбрать {product.name}" />{/if}
					<a href="/admin/ingredients/{product.id}"><strong>{product.name}</strong></a>
					{#if product.status === 'pending'}<span class="chip">ждёт проверки</span>{/if}
					<span class="muted">теги: {(data.tags[String(product.id)] ?? []).join(', ') || 'нет'}</span>
				</li>
			{:else}
				<li class="muted">Ничего не найдено.</li>
			{/each}
		</ul>
		{#if data.pending && data.products.length}
			<p class="muted">Подтверждая, вы ручаетесь, что все аллергены отмечены.</p>
			<div><button class="btn" type="submit">Подтвердить выбранные</button></div>
		{/if}
	</form>
</main>
