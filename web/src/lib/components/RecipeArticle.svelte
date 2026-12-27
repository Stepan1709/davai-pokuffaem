<script lang="ts">
	import { duration } from '#lib/steptime.js';
	/** The body of a recipe as readers and moderators see it. */
	import type { Snippet } from 'svelte';
	import Field from './Field.svelte';
	import Notice from './Notice.svelte';
	import { energy, lasting, nutrient } from '#lib/format.js';
	import type { RecipePage } from '#lib/types.js';

	let {
		recipe: r,
		servings = true,
		actions,
		menu,
		underIngredients
	}: { recipe: RecipePage; servings?: boolean; actions?: Snippet; menu?: Snippet; underIngredients?: Snippet } = $props();
</script>

<article>
	<div class="recipe-head">
		{#if menu}<div class="card-corner">{@render menu()}</div>{/if}
		<div>
			<h1>{r.title}</h1>
			{#if r.sporty}<p><a class="chip chip-link" href="/catalog?sporty=1" title="Другие спортивные рецепты">Спортивный</a> мало калорий и углеводов, много белка.</p>{/if}
			<div class="tags">
				{#each r.tags as tag (tag.link)}<a class="chip chip-link" href={tag.link} title="Похожие рецепты в каталоге">{tag.label}</a>{/each}
			</div>
			<div class="meta">
				{#if r.active_minutes}<span>активно {lasting(r.active_minutes)}</span>{/if}
				{#if r.total_minutes}<span>всего {lasting(r.total_minutes)}</span>{/if}
				<span>порций: {r.servings}</span>
			</div>
			{@render actions?.()}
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

	{#if servings}
	<form class="row" method="get" style="align-items: end; margin-bottom: 1.5rem">
		<div style="width: 9rem"><Field label="Число порций" name="servings" type="number" value={r.servings} /></div>
		<button class="btn btn-secondary" type="submit">Пересчитать</button>
	</form>
	{/if}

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
		{@render underIngredients?.()}
	</div>

	<div class="card" style="margin-bottom: 1.5rem">
		<h2>Шаги</h2>
		<ol class="steps">
			{#each r.steps as step, i (i)}
				<li>
					{step.text}{#if step.seconds}{' '}<em class="muted">(таймер: {duration(step.seconds)})</em>{/if}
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
					<tr><th>На порцию</th><td>{energy(r.per_serving.kcal)}</td><td>{nutrient(r.per_serving.protein)}</td><td>{nutrient(r.per_serving.fat)}</td><td>{nutrient(r.per_serving.carbs)}</td></tr>
					{#if r.per_100g}<tr><th>На 100 г</th><td>{energy(r.per_100g.kcal)}</td><td>{nutrient(r.per_100g.protein)}</td><td>{nutrient(r.per_100g.fat)}</td><td>{nutrient(r.per_100g.carbs)}</td></tr>{/if}
					<tr><th>Всё блюдо ({r.servings} порц.)</th><td>{energy(r.whole.kcal)}</td><td>{nutrient(r.whole.protein)}</td><td>{nutrient(r.whole.fat)}</td><td>{nutrient(r.whole.carbs)}</td></tr>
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
				<p class="muted">На порцию: {energy(variant.per_serving.kcal)} ккал, белки {nutrient(variant.per_serving.protein)} г, жиры {nutrient(variant.per_serving.fat)} г, углеводы {nutrient(variant.per_serving.carbs)} г.{#if variant.missing.length} КБЖУ неполное: нет данных по {variant.missing.join(', ')}.{/if}</p>
			{/each}
		</div>
	{/if}

	{#if r.description}
		<div class="card" style="margin-bottom: 1.5rem"><h2>О блюде</h2><p class="text" style="white-space: pre-line">{r.description}</p></div>
	{/if}
</article>
