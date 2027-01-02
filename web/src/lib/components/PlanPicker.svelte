<script lang="ts">
	/** On the page of a recipe: puts it on a day of one's plan, for so many servings. */
	import { dishes } from '#lib/format.js';
	import { dayTitle } from '#lib/plan.js';
	import { putOnDay } from '#lib/planned.js';

	type Choice = { day: string; dishes: number; has: boolean };
	let { open = $bindable(false), slug, servings }: { open?: boolean; slug: string; servings: number } = $props();

	let days: Choice[] | null = $state(null);
	// svelte-ignore state_referenced_locally
	let count = $state(servings);
	let error = $state('');
	let busy = $state(false);

	async function load() {
		const reply = await fetch(`/my/plan/for/${slug}`).catch(() => null);
		if (reply?.ok) days = ((await reply.json()) as { days: Choice[] }).days;
		else error = 'Не удалось загрузить план, попробуйте ещё раз.';
	}

	async function put(day: string) {
		if (busy) return;
		busy = true;
		error = await putOnDay(slug, day, count);
		if (!error) await load();
		busy = false;
	}

	function shown(dialog: HTMLDialogElement) {
		dialog.showModal();
		void load();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => dialog.removeEventListener('close', closed);
	}
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

<dialog class="ym-hide-content report-dialog picker-dialog" {@attach shown} onclick={backdrop} aria-labelledby="plan-title">
	<div class="form">
		<!-- The focus goes here, not to the number: on a phone it would call the keyboard over the days. -->
		<!-- svelte-ignore a11y_autofocus -->
		<h2 id="plan-title" tabindex="-1" autofocus>В мой план</h2>
		<label class="plan-servings">Порций <input class="ym-disable-keys" type="number" min="1" max="100" bind:value={count} /></label>
		<div class="picker-results" aria-live="polite">
			{#if days === null}
				{#if !error}<p class="muted">Загружаем…</p>{/if}
			{:else}
				<ul class="people-list plan-choices">
					{#each days as one (one.day)}
						<li class="invite-row">
							<span>{dayTitle(one.day)}{#if one.dishes}<br /><small class="muted">{dishes(one.dishes)} в плане</small>{/if}</span>
							{#if one.has}<span class="chip">уже там</span>{:else}<button class="btn btn-secondary" type="button" disabled={busy} aria-label="Добавить на {dayTitle(one.day)}" onclick={() => put(one.day)}>Добавить</button>{/if}
						</li>
					{/each}
				</ul>
			{/if}
		</div>
		{#if error}<p class="field-error" role="alert">{error}</p>{/if}
		<div class="row"><a class="btn" href="/my/plan">Открыть план</a><button class="btn btn-secondary" type="button" onclick={() => (open = false)}>Закрыть</button></div>
	</div>
</dialog>
