<script lang="ts">
	import Field from '#lib/components/Field.svelte';
	import Check from '#lib/components/Check.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	const values = $derived((form?.values ?? data.values) as typeof data.values);
	const errors = $derived((form?.errors ?? data.errors) as Record<string, string>);
	const options = (map: Record<string, string>, empty: string): [string, string][] => [['', empty], ...Object.entries(map)];
	const text = (key: string) => String(values[key] ?? '');
</script>

<svelte:head><title>Анкета — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="stack" style="max-width: 44rem; margin-inline: auto">
		<h1>Анкета</h1>
		<p>Анкета необязательна: её можно пропустить и заполнить позже. По ней на страницах рецептов показывается, что вам не подходит, и предлагаются замены.</p>
		{#if data.saved}<Notice kind="ok">Анкета сохранена.</Notice>{/if}
		{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}

		<form class="card form" method="post" action="?/save">
			<Field label="Цель" name="goal" as="select" value={text('goal')} options={options(data.goals, 'не указана')} error={errors.goal} />
			<Field label="Тип питания" name="diet" as="select" value={text('diet')} options={options(data.diets, 'обычный')} error={errors.diet} />
			<fieldset class="line">
				<legend>Аллергии и непереносимости</legend>
				{#each Object.entries(data.allergens) as [code, name] (code)}
					<Check name="allergy" value={code} checked={values.allergies.includes(code)}>{name}</Check>
				{/each}
				{#if errors.allergies}<p class="field-error">{errors.allergies}</p>{/if}
			</fieldset>
			<Field label="Нелюбимые продукты (по одному в строке, названия из справочника)" name="dislikes" as="textarea" rows={4} value={text('dislikes')} error={errors.dislikes} />
			<h2>Суточные цели по КБЖУ</h2>
			<div class="filters">
				{#each [['kcal', 'Калории, ккал'], ['protein', 'Белки, г'], ['fat', 'Жиры, г'], ['carbs', 'Углеводы, г']] as [key, label] (key)}
					<Field {label} name={key} inputmode="numeric" value={text(key)} error={errors[key]} />
				{/each}
			</div>
			{#if !data.consented}
				<p class="muted">
					Аллергии, непереносимости и цели относятся к данным о здоровье. Мы сохраним их, только если вы дадите отдельное согласие. Его можно отозвать в любой момент: анкета будет удалена. Подробнее в <a href="/policy">политике обработки персональных данных</a>.
				</p>
				<Check name="health_consent" error={errors.consent}>Согласен(на) на обработку данных о здоровье, указанных в анкете</Check>
			{/if}
			<div><button class="btn" type="submit">Сохранить анкету</button></div>
		</form>

		{#if data.consented}
			<form method="post" action="?/revoke"><button class="btn btn-secondary" type="submit">Отозвать согласие и удалить анкету</button></form>
		{/if}

		<form class="card form" method="post" action="?/birthday">
			<h2>День рождения</h2>
			<p class="muted">В этот день на главной появится праздничная подборка. Год не нужен. Оставьте поля пустыми, чтобы удалить дату.</p>
			<div class="filters">
				<Field label="День" name="day" inputmode="numeric" value={data.owner.birth_day ?? ''} />
				<Field label="Месяц (числом)" name="month" inputmode="numeric" value={data.owner.birth_month ?? ''} />
			</div>
			<div class="row">
				<button class="btn" type="submit">Сохранить дату</button>
				{#if data.owner.birth_day}<a class="btn btn-secondary" href="/collections/birthday">Посмотреть подборку</a>{/if}
			</div>
		</form>

		<div class="card stack">
			<h2>Мои данные</h2>
			<p><a class="btn btn-secondary" href="/profile/export" data-sveltekit-reload>Скачать мои данные</a> <span class="muted">(файл JSON)</span></p>
			<form class="form danger-zone" method="post" action="?/delete" style="margin-top: 0">
				<Check name="confirm">Удалить аккаунт и личные данные безвозвратно. Опубликованные рецепты останутся без автора.</Check>
				<div><button class="btn btn-danger" type="submit">Удалить аккаунт</button></div>
			</form>
		</div>
	</div>
</main>
