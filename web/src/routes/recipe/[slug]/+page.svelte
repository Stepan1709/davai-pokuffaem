<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import Verdict from '#lib/components/Verdict.svelte';
	import { num } from '#lib/format.js';

	let { data, form } = $props();
	const r = $derived(data.recipe);
	const signedIn = $derived(!!data.session.user);
</script>

<svelte:head>
	<title>{r.title} — Давай покуфаем</title>
	{#if !r.complete}<meta name="robots" content="noindex" />{/if}
	{@html '<script type="application/ld+json">' + r.markup + '</script>'}
</svelte:head>

<main class="container">
	{#if data.verdict}<Verdict verdict={data.verdict} />{/if}

	<article>
		<div class="recipe-head">
			<div>
				<h1>{r.title}</h1>
				{#if r.sporty}<p><span class="chip">Спортивный</span> мало калорий и углеводов, много белка.</p>{/if}
				<div class="tags">
					{#if r.dish_type}<span class="chip">{r.dish_type}</span>{/if}
					{#if r.cuisine}<span class="chip">{r.cuisine} кухня</span>{/if}
					{#if r.difficulty}<span class="chip">{r.difficulty}</span>{/if}
				</div>
				<div class="meta">
					{#if r.active_minutes}<span>активно {r.active_minutes} мин</span>{/if}
					{#if r.total_minutes}<span>всего {r.total_minutes} мин</span>{/if}
					<span>порций: {r.servings}</span>
				</div>
				<div class="row" style="margin-top: 1rem">
					<a class="btn" href="/cook/{data.slug}?servings={r.servings}">Готовить по шагам</a>
					{#if !signedIn}
						<a class="btn btn-secondary" href="/auth/login?next=/recipe/{data.slug}/">Войдите, чтобы добавить в избранное</a>
					{:else if data.kept}
						<form method="post" action="?/drop"><input type="hidden" name="back" value="recipe" /><button class="btn btn-secondary" type="submit">Убрать из избранного</button></form>
					{:else if data.confirmed}
						<form method="post" action="?/keep"><button class="btn btn-secondary" type="submit">В избранное</button></form>
					{:else}
						<span class="muted">Подтвердите почту, чтобы добавлять рецепты в избранное.</span>
					{/if}
				</div>
				{#if form?.error}<Notice>{form.error}</Notice>{/if}
			</div>
			{#if r.photos.length}
				<div class="photos">
					{#each r.photos as photo, i (photo.large)}
						<a href={photo.large} class={{ main: i === 0 }}>
							<img src={photo.medium} alt={r.title} width={photo.width} height={photo.height} loading={i ? 'lazy' : 'eager'} />
						</a>
					{/each}
				</div>
			{/if}
		</div>

		<form class="row" method="get" style="align-items: end; margin-bottom: 1.5rem">
			<div style="width: 9rem"><Field label="Число порций" name="servings" type="number" value={r.servings} /></div>
			<button class="btn btn-secondary" type="submit">Пересчитать</button>
		</form>

		<div class="card" style="margin-bottom: 1.5rem">
			<h2>Ингредиенты</h2>
			<ul class="ingredients">
				{#each r.lines as line, i (i)}
					{#if line.group && (i === 0 || r.lines[i - 1].group !== line.group)}<li class="group">{line.group}</li>{/if}
					<li>
						{line.name} —
						{#if line.to_taste}по вкусу{:else}{line.quantity} {line.unit}{#if line.grams} (≈ {line.grams} г){/if}{/if}{#if line.optional}, по желанию{/if}
					</li>
				{/each}
			</ul>
		</div>

		<div class="card" style="margin-bottom: 1.5rem">
			<h2>Шаги</h2>
			<ol class="steps">
				{#each r.steps as step, i (i)}
					<li>
						{step.text}{#if step.minutes}{' '}<em class="muted">(таймер: {step.minutes} мин)</em>{/if}
						{#if step.photo}<a href={step.photo_large}><img src={step.photo} alt="Шаг {i + 1}" loading="lazy" /></a>{/if}
					</li>
				{/each}
			</ol>
		</div>

		<div class="card" style="margin-bottom: 1.5rem">
			<h2>КБЖУ</h2>
			{#if r.missing.length}<Notice>КБЖУ неполное: в справочнике нет данных по продуктам: {r.missing.join(', ')}.</Notice>{/if}
			<div class="table-wrap">
				<table class="table">
					<thead><tr><th></th><th>ккал</th><th>белки, г</th><th>жиры, г</th><th>углеводы, г</th></tr></thead>
					<tbody>
						<tr><th>На порцию</th><td>{num(r.per_serving.kcal)}</td><td>{num(r.per_serving.protein)}</td><td>{num(r.per_serving.fat)}</td><td>{num(r.per_serving.carbs)}</td></tr>
						{#if r.per_100g}<tr><th>На 100 г</th><td>{num(r.per_100g.kcal)}</td><td>{num(r.per_100g.protein)}</td><td>{num(r.per_100g.fat)}</td><td>{num(r.per_100g.carbs)}</td></tr>{/if}
						<tr><th>Всё блюдо ({r.servings} порц.)</th><td>{num(r.whole.kcal)}</td><td>{num(r.whole.protein)}</td><td>{num(r.whole.fat)}</td><td>{num(r.whole.carbs)}</td></tr>
					</tbody>
				</table>
			</div>
		</div>

		{#if r.variants.length}
			<div class="card" style="margin-bottom: 1.5rem">
				<h2>Варианты</h2>
				{#each r.variants as variant (variant.name)}
					<h3>{variant.name}</h3>
					<ul>{#each variant.changes as change (change)}<li>{change}</li>{/each}</ul>
					<p class="muted">На порцию: {num(variant.per_serving.kcal)} ккал, белки {num(variant.per_serving.protein)} г, жиры {num(variant.per_serving.fat)} г, углеводы {num(variant.per_serving.carbs)} г.{#if variant.missing.length} КБЖУ неполное: нет данных по {variant.missing.join(', ')}.{/if}</p>
				{/each}
			</div>
		{/if}

		{#if r.description}
			<div class="card" style="margin-bottom: 1.5rem"><h2>О блюде</h2><p class="text" style="white-space: pre-line">{r.description}</p></div>
		{/if}
	</article>

	{#if data.can_report}
		<form class="card form" method="post" action="?/report">
			<Field label="Пожаловаться на рецепт" name="reason" as="textarea" rows={2} maxlength={500} required />
			<div><button class="btn btn-secondary" type="submit">Пожаловаться</button></div>
		</form>
	{/if}
</main>
