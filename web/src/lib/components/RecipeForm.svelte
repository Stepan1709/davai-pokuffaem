<script lang="ts">
	import Field from './Field.svelte';
	import Notice from './Notice.svelte';
	import { listen, longest, duration, spoken, times, type Ear, type Time } from '#lib/steptime.js';
	import { untrack } from 'svelte';
	import { blankLine, blankStep, type EditorData, type LineValues, type StepValues, type SubData } from '#lib/editor.js';

	let { ctx }: { ctx: EditorData } = $props();

	// The form is made from what the API sent; rows are added and removed here.
	const start = untrack(() => $state.snapshot(ctx));
	const emptySub = (): SubData => ({ name: '', quantity: '', unit_id: null, remove: false, ok: false, awaiting: false, pending: false });
	/** A replacement field for every kind of variant, so that the inputs can be bound. */
	function filled(line: LineValues): LineValues {
		for (const kind of Object.keys(start.kinds)) line.subs[kind] ??= emptySub();
		return line;
	}
	const fresh = () => filled(blankLine());
	let lines = $state<LineValues[]>(
		(start.values.lines.length ? start.values.lines : [blankLine(), blankLine(), blankLine()]).map(filled)
	);
	/** The timer of a step follows its text until the author sets it by hand. */
	const ears = new WeakMap<object, Ear>();
	let steps = $state<StepValues[]>(start.values.steps.length ? start.values.steps : [blankStep(), blankStep()]);

	let suggestions = $state<string[]>([]);
	let typing: ReturnType<typeof setTimeout> | undefined;

	/** Heard once as it was before the first change, so that an old text does not fill the timer. */
	const listening = (step: StepValues) => () => {
		untrack(() => {
			if (!ears.has(step)) ears.set(step, listen(step));
		});
	};
	function heard(step: StepValues, text: string) {
		const timer = ears.get(step)?.hear(text, step);
		if (timer) Object.assign(step, timer);
	}
	function timed(step: StepValues) {
		if (!step.minutes.trim() && !step.seconds.trim()) ears.get(step)?.erased();
	}
	/** The timer of a step in seconds, as far as it is typed right. */
	const set = (step: StepValues) => (Number(step.minutes) || 0) * 60 + (Number(step.seconds) || 0);

	const values = start.values;
	const errors = start.errors;
	const gram = start.units.find((unit) => unit.code === 'g')?.id ?? start.units[0]?.id ?? 0;
	const optionList = (map: Record<string, string>): [string, string][] => [['', 'не указано'], ...Object.entries(map)];

	function typed(value: string) {
		clearTimeout(typing);
		if (value.length < 2) return;
		typing = setTimeout(async () => {
			const answer = await fetch('/ingredients/search?q=' + encodeURIComponent(value)).catch(() => null);
			if (answer?.ok) suggestions = await answer.json();
		}, 200);
	}

	async function chosen(line: LineValues) {
		const answer = await fetch('/my/recipes/conflicts?name=' + encodeURIComponent(line.name)).catch(() => null);
		if (!answer?.ok) return;
		const found: { kinds: string[]; alternatives: Record<string, string[]> } = await answer.json();
		line.conflicts = found.kinds;
		line.alternatives = found.alternatives;
	}

	function hints(field: string) {
		return start.typos[field] ?? [];
	}

</script>

{#snippet several(step: StepValues, found: Time[])}
	{#if found.length > 1}
		<p class="step-hint" role="status">
			В этом шаге несколько действий, и у каждого своё время: {spoken(found.map((time) => time.words))}. Лучше разделить их на отдельные шаги, тогда у каждого будет свой таймер.{#if set(step) && set(step) === longest(found)}{' '}Пока стоит самое долгое: {duration(set(step))}.{/if}
		</p>
	{:else if found.length && set(step) === found[0].seconds}
		<p class="muted step-took">Время взято из текста шага. Можно изменить или стереть.</p>
	{/if}
{/snippet}

<form class="form" method="post" action="?/save" enctype="multipart/form-data">
	{#each ['products', 'ingredients', 'steps'] as key (key)}
		{#if errors[key]}<Notice>{errors[key]}</Notice>{/if}
	{/each}

	<div class="card form">
		<Field label="Название" name="title" value={values.title} error={errors.title} />
		{#each hints('title') as typo (typo.word)}<p class="typo">Возможная опечатка: <mark>{typo.word}</mark> → {typo.suggestion}</p>{/each}
		<Field label="Описание" name="description" as="textarea" rows={3} value={values.description} error={errors.description} />
		{#each hints('description') as typo (typo.word)}<p class="typo">Возможная опечатка: <mark>{typo.word}</mark> → {typo.suggestion}</p>{/each}
		<div class="filters">
			<Field label="Кухня" name="cuisine" as="select" value={values.cuisine} options={optionList(start.cuisines)} error={errors.cuisine} />
			<Field label="Тип блюда" name="dish_type" as="select" value={values.dish_type} options={optionList(start.dish_types)} error={errors.dish_type} />
			<Field label="Сложность" name="difficulty" as="select" value={values.difficulty} options={optionList(start.difficulties)} error={errors.difficulty} />
			<Field label="Число порций" name="servings" inputmode="decimal" value={values.servings} error={errors.servings} />
			<Field label="Активное время, мин" name="active_minutes" inputmode="decimal" value={values.active_minutes} error={errors.active_minutes} />
			<Field label="Общее время, мин" name="total_minutes" inputmode="decimal" value={values.total_minutes} error={errors.total_minutes} />
			<Field label="Вес готового блюда, г" name="finished_weight" inputmode="decimal" value={values.finished_weight} error={errors.finished_weight} hint="Необязательно: по нему считается КБЖУ на 100 г." />
		</div>
	</div>

	<div class="card form">
		<h2>Ингредиенты</h2>
		<p class="muted">
			Выберите продукт из подсказок. Нет нужного? <a href="/ingredients/propose">Предложите новый продукт</a>. Пустое количество значит «по вкусу». Пустые строки пропускаются.
		</p>
		<datalist id="products">{#each suggestions as name (name)}<option value={name}></option>{/each}</datalist>
		<input type="hidden" name="ing_count" value={lines.length} />
		{#each lines as line, i (i)}
			<fieldset class="line">
				<input type="hidden" name="ing_key_{i}" value={line.key} />
				<div class="filters ing-row">
					<div class="field">
						<label for="ing_name_{i}">Продукт</label>
						<input id="ing_name_{i}" name="ing_name_{i}" list="products" autocomplete="off" bind:value={line.name} oninput={() => typed(line.name)} onchange={() => chosen(line)} />
					</div>
					<div class="field">
						<label for="ing_qty_{i}">Количество</label>
						<input id="ing_qty_{i}" name="ing_qty_{i}" inputmode="decimal" bind:value={line.quantity} />
					</div>
					<div class="field">
						<label for="ing_unit_{i}">Единица</label>
						<select id="ing_unit_{i}" name="ing_unit_{i}" value={line.unit_id ?? gram}>
							{#each start.units as unit (unit.id)}<option value={unit.id}>{unit.name}</option>{/each}
						</select>
					</div>
				</div>
				<!-- Groups are not asked for any more; a recipe that has them keeps them. -->
				<input type="hidden" name="ing_group_{i}" value={line.group} />
				<label class="check"><input type="checkbox" name="ing_optional_{i}" bind:checked={line.optional} /> <span>необязательный ингредиент (добавлять по желанию)</span></label>
				{#if errors['ing_' + i]}<p class="field-error">{errors['ing_' + i]}</p>{/if}

				{#each Object.entries(start.kinds) as [kind, kindName] (kind)}
					{#if line.conflicts.includes(kind) || line.subs[kind].name || line.subs[kind].remove}
						<fieldset class="sub">
							<legend>{kindName}: заменить на</legend>
							{#if line.alternatives?.[kind]?.length && !line.subs[kind].name && !line.subs[kind].remove}
								<p class="alt-hint">
									Безопасный аналог из справочника:
									{#each line.alternatives[kind] as alternative (alternative)}
										<button type="button" class="btn btn-secondary btn-small" onclick={() => (line.subs[kind].name = alternative)}>{alternative}</button>
									{/each}
								</p>
							{/if}
							<div class="filters">
								<div class="field">
									<label for="sub_{i}_{kind}_name">Продукт</label>
									<input id="sub_{i}_{kind}_name" name="sub_{i}_{kind}_name" list="products" autocomplete="off" bind:value={line.subs[kind].name} oninput={() => typed(line.subs[kind].name)} />
								</div>
								<div class="field">
									<label for="sub_{i}_{kind}_qty">Количество (пусто: как в рецепте)</label>
									<input id="sub_{i}_{kind}_qty" name="sub_{i}_{kind}_qty" inputmode="decimal" bind:value={line.subs[kind].quantity} />
								</div>
								<div class="field">
									<label for="sub_{i}_{kind}_unit">Единица</label>
									<select id="sub_{i}_{kind}_unit" name="sub_{i}_{kind}_unit" value={line.subs[kind].unit_id ?? gram}>
										{#each start.units as unit (unit.id)}<option value={unit.id}>{unit.name}</option>{/each}
									</select>
								</div>
							</div>
							<label class="check"><input type="checkbox" name="sub_{i}_{kind}_remove" bind:checked={line.subs[kind].remove} /> <span>просто убрать</span></label>
							{#if line.subs[kind].awaiting}
								<p class="field-error">Состав строки изменился: подтвердите замену, иначе она не будет показана.</p>
								<label class="check"><input type="checkbox" name="sub_{i}_{kind}_ok" /> <span>подтверждаю замену</span></label>
							{/if}
							{#if line.subs[kind].pending}<p class="muted">Продукт замены ещё не проверен администратором: вариант появится после проверки.</p>{/if}
							{#if errors['sub_' + i + '_' + kind]}<p class="field-error">{errors['sub_' + i + '_' + kind]}</p>{/if}
						</fieldset>
					{/if}
				{/each}
				{#if lines.length > 1}
					<button type="button" class="link-button" onclick={() => lines.splice(i, 1)}>убрать строку</button>
				{/if}
			</fieldset>
		{/each}
		<div><button type="button" class="btn btn-secondary" onclick={() => lines.push(fresh())}>+ Ингредиент</button></div>
	</div>

	<div class="card form">
		<h2>Шаги</h2>
		<input type="hidden" name="step_count" value={steps.length} />
		{#each steps as step, i (i)}
			<fieldset class="line" {@attach listening(step)}>
				<div class="field">
					<label for="step_text_{i}">Шаг {i + 1}</label>
					<textarea id="step_text_{i}" name="step_text_{i}" rows="3" bind:value={step.text} oninput={(event) => heard(step, event.currentTarget.value)}></textarea>
				</div>
				{#each hints('step_' + (i + 1)) as typo (typo.word)}<p class="typo">Возможная опечатка: <mark>{typo.word}</mark> → {typo.suggestion}</p>{/each}
				<div class="step-timer" role="group" aria-label="Таймер шага {i + 1}">
					<span class="label">Таймер (необязательно)</span>
					<input id="step_minutes_{i}" name="step_minutes_{i}" inputmode="numeric" maxlength="5" aria-label="Минуты" bind:value={step.minutes} oninput={() => timed(step)} /> мин
					<input id="step_seconds_{i}" name="step_seconds_{i}" inputmode="numeric" maxlength="2" aria-label="Секунды" bind:value={step.seconds} oninput={() => timed(step)} /> сек
				</div>
				{@render several(step, times(step.text))}
				{#if errors['step_' + i]}<p class="field-error">{errors['step_' + i]}</p>{/if}
				{#if step.photo_key}
					<img class="thumb" src={start.thumbs[step.photo_key]} alt="Фото шага {i + 1}" />
					<input type="hidden" name="step_photo_key_{i}" value={step.photo_key} />
					<label class="check"><input type="checkbox" name="step_photo_drop_{i}" /> <span>убрать фото</span></label>
				{/if}
				<div class="field">
					<label for="step_photo_new_{i}">{step.photo_key ? 'Заменить фото шага' : 'Фото шага (необязательно)'}</label>
					<input id="step_photo_new_{i}" type="file" name="step_photo_new_{i}" accept="image/jpeg,image/png,image/webp" />
				</div>
				{#if errors['photo_step_' + i]}<p class="field-error">{errors['photo_step_' + i]}</p>{/if}
				{#if steps.length > 1}<button type="button" class="link-button" onclick={() => steps.splice(i, 1)}>убрать шаг</button>{/if}
			</fieldset>
		{/each}
		<div><button type="button" class="btn btn-secondary" onclick={() => steps.push(blankStep())}>+ Шаг</button></div>
	</div>

	<div class="card form">
		<h2>Фото блюда</h2>
		<p class="muted">
			Необязательно: рецепт можно отправить и без фото, но с фото его охотнее готовят. Фото смотрит человек, поэтому рецепт с новым фото проверяется дольше. JPEG, PNG или WebP до 8 МБ, не больше {start.max_photos} штук. Данные съёмки (место, камера) удаляются.
		</p>
		<div class="photos">
			{#each values.photos as key (key)}
				<label class="check" style="flex-direction: column">
					<img class="thumb" src={start.thumbs[key]} alt="Фото блюда" />
					<span><input type="checkbox" name="photo_keep" value={key} checked /> оставить</span>
				</label>
			{/each}
		</div>
		<div class="field">
			<label for="photo_new">Добавить фото блюда</label>
			<input id="photo_new" type="file" name="photo_new" accept="image/jpeg,image/png,image/webp" multiple />
		</div>
		{#if errors.photos}<p class="field-error">{errors.photos}</p>{/if}
	</div>

	<div class="row">
		<button class="btn btn-secondary" type="submit" name="action" value="save">Сохранить черновик</button>
		<button class="btn" type="submit" name="action" value="submit">Отправить</button>
	</div>
</form>
