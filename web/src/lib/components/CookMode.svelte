<script lang="ts">
	import { duration } from '#lib/steptime.js';
	/** One step at a time, several timers, marks on the ingredients; all kept in the browser. */
	import { onMount, type Snippet } from 'svelte';
	import { Bell } from '#lib/bell.svelte.js';
	import { check, clock, due, empty, left, restore, start, stop, type CookState } from '#lib/cook.js';
	import { goal } from '#lib/metrika.js';
	import type { RecipePage } from '#lib/types.js';

	let { recipe, storageKey, back, finish }: { recipe: RecipePage; storageKey: string; back: string; /** Shown under the last step. */ finish?: Snippet<[busy: boolean, forget: () => void]> } = $props();

	let cook = $state<CookState>(empty());
	let now = $state(Date.now());
	let showIngredients = $state(false);
	let canFullscreen = $state(false);
	let canAskNotify = $state(false);
	let worker: ServiceWorkerRegistration | undefined;
	const bell = new Bell();
	let lastSignal = 0;
	const announced: Record<number, number> = {};

	const steps = $derived(recipe.steps);
	const ringing = $derived(due(cook, now));

	function save() {
		try {
			localStorage.setItem(storageKey, JSON.stringify(cook));
		} catch {
			// Storage may be forbidden (private mode): the cook then lives until the page is closed.
		}
	}

	let finished = false;
	function go(step: number) {
		cook = { ...cook, step: Math.min(Math.max(step, 0), steps.length - 1) };
		if (cook.step === steps.length - 1 && !finished) {
			finished = true;
			goal('cook_last_step');
		}
		save();
	}

	/** The sound that fits the timers; called at every change and every half a second. */
	function sound() {
		bell.set(ringing.length ? 'ring' : cook.timers.length ? 'quiet' : 'off');
	}

	function notify(step: number) {
		if (!('Notification' in window) || Notification.permission !== 'granted') return;
		const title = `Таймер: шаг ${step + 1}`;
		const options = { body: recipe.title, tag: `${storageKey}:${step}` };
		// Android shows notifications only through a service worker.
		if (worker) {
			worker.showNotification(title, options).catch(() => {});
			return;
		}
		try {
			new Notification(title, options);
		} catch {
			// Not supported.
		}
	}

	function tick() {
		now = Date.now();
		sound();
		if (!ringing.length) return;
		for (const timer of ringing) {
			if (announced[timer.step] !== timer.end) {
				announced[timer.step] = timer.end;
				notify(timer.step);
			}
		}
		// The signal repeats until it is switched off, so one missed while away is heard on return.
		if (now - lastSignal >= 3000) {
			lastSignal = now;
			navigator.vibrate?.([400, 200, 400]);
		}
	}

	function keepAwake() {
		if (!navigator.wakeLock || document.visibilityState !== 'visible') return;
		navigator.wakeLock.request('screen').catch(() => {});
	}

	function startTimer(step: number, seconds: number) {
		now = Date.now();
		cook = start(cook, step, seconds, now);
		// Right at the touch: later a phone would not let it play.
		sound();
		save();
	}

	function dropTimer(step: number) {
		cook = stop(cook, step);
		sound();
		save();
	}

	/** The dish is done: the next time starts from the first step, with nothing marked. */
	function forget() {
		try {
			localStorage.removeItem(storageKey);
		} catch {
			// No storage.
		}
	}

	function mark(line: number, on: boolean) {
		cook = check(cook, line, on);
		save();
	}

	function fullscreen() {
		const action = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
		action.catch(() => {});
	}

	onMount(() => {
		let saved = null;
		try {
			saved = localStorage.getItem(storageKey);
		} catch {
			// No storage.
		}
		cook = restore(saved);
		cook.step = Math.min(cook.step, steps.length - 1);
		canFullscreen = !!document.documentElement.requestFullscreen;
		canAskNotify = 'Notification' in window && Notification.permission === 'default';
		if ('serviceWorker' in navigator) {
			navigator.serviceWorker.register('/cook_sw.js').then((registration) => (worker = registration)).catch(() => {});
		}
		const onVisible = () => {
			if (document.visibilityState === 'visible') {
				keepAwake();
				lastSignal = 0;
				tick();
			}
		};
		const onKey = (event: KeyboardEvent) => {
			if ((event.target as HTMLElement).tagName === 'INPUT') return;
			if (event.key === 'ArrowRight') go(cook.step + 1);
			if (event.key === 'ArrowLeft') go(cook.step - 1);
			if (event.key === 'Escape') showIngredients = false;
		};
		document.addEventListener('visibilitychange', onVisible);
		document.addEventListener('keydown', onKey);
		// Not "pointerdown": for a finger only its end allows a sound.
		const onTouch = () => bell.touched();
		document.addEventListener('touchend', onTouch);
		document.addEventListener('click', onTouch);
		// Newer iPhones are told directly that this is to be heard with the sound switched off.
		const session = (navigator as unknown as { audioSession?: { type: string } }).audioSession;
		if (session) session.type = 'playback';
		if (navigator.mediaSession && 'MediaMetadata' in window) {
			// What the locked screen shows; "pause" there switches the signal off.
			navigator.mediaSession.metadata = new MediaMetadata({ title: `Таймер: ${recipe.title}` });
			navigator.mediaSession.setActionHandler('pause', () => ringing.forEach((timer) => dropTimer(timer.step)));
			navigator.mediaSession.setActionHandler('play', () => bell.touched());
		}
		keepAwake();
		tick();
		const timer = setInterval(tick, 500);
		return () => {
			clearInterval(timer);
			document.removeEventListener('visibilitychange', onVisible);
			document.removeEventListener('keydown', onKey);
			document.removeEventListener('touchend', onTouch);
			document.removeEventListener('click', onTouch);
			bell.close();
			if (session) session.type = 'auto';
			if (navigator.mediaSession) {
				navigator.mediaSession.metadata = null;
				navigator.mediaSession.setActionHandler('pause', null);
				navigator.mediaSession.setActionHandler('play', null);
			}
		};
	});
</script>

<div class="cook">
	<header class="cook-bar">
		<a href={back}>← К рецепту</a>
		<button type="button" class="btn btn-secondary" onclick={() => (showIngredients = true)}>Ингредиенты</button>
		{#if canFullscreen}<button type="button" class="btn btn-secondary" onclick={fullscreen}>Во весь экран</button>{/if}
		{#if canAskNotify}
			<button type="button" class="btn btn-secondary" onclick={() => Notification.requestPermission().then(() => (canAskNotify = false))}>Включить уведомления</button>
		{/if}
	</header>

	<main class="container">
		<h1>{recipe.title}</h1>

		{#if cook.timers.length}
			<ul class="cook-timers" aria-live="assertive">
				{#each cook.timers as timer (timer.step)}
					<li class={{ done: !left(timer, now) }}>
						<button type="button" class="btn btn-secondary" onclick={() => go(timer.step)}>
							Шаг {timer.step + 1}: {left(timer, now) ? clock(left(timer, now)) : 'готово!'}
						</button>
						<button type="button" class="btn btn-secondary" onclick={() => dropTimer(timer.step)}>{left(timer, now) ? 'Отменить' : 'Выключить сигнал'}</button>
					</li>
				{/each}
			</ul>
			{#if bell.blocked}<p class="cook-sound" role="alert">Звук пока выключен браузером: коснитесь экрана, чтобы услышать сигнал.</p>{/if}
		{/if}

		{#each steps as step, i (i)}
			{#if i === cook.step}
				<section class="cook-step">
					<p class="cook-number">Шаг {i + 1} из {steps.length}</p>
					<p class="cook-text">{step.text}</p>
					{#if step.photo_large}<img src={step.photo_large} alt="Шаг {i + 1}" />{/if}
					{#if step.seconds}
						<p><button type="button" class="btn btn-accent" data-goal="timer" onclick={() => startTimer(i, step.seconds ?? 0)}>Запустить таймер: {duration(step.seconds)}</button></p>
						<p><button type="button" class="link-btn muted" onclick={() => bell.try()}>Проверить звук</button></p>
					{/if}
					{#if finish && i === steps.length - 1}
						<div class="cook-finish"><p>Готово? Приятного аппетита!</p>{@render finish(cook.timers.length > 0, forget)}</div>
					{/if}
				</section>
			{/if}
		{/each}
	</main>

	<nav class="cook-nav" aria-label="Шаги">
		<button type="button" class="btn btn-secondary" disabled={cook.step === 0} onclick={() => go(cook.step - 1)}>← Назад</button>
		<button type="button" class="btn" disabled={cook.step === steps.length - 1} onclick={() => go(cook.step + 1)}>Вперёд →</button>
	</nav>

	{#if showIngredients}
		<section class="cook-ingredients" aria-label="Ингредиенты">
			<h2>Ингредиенты</h2>
			<form method="get" class="row" style="align-items: end; margin-bottom: 1rem">
				<label for="servings" class="label">Число порций</label>
				<input id="servings" name="servings" type="number" min="1" max="100" value={recipe.servings} style="width: 6rem" />
				<button class="btn btn-secondary" type="submit">Пересчитать</button>
			</form>
			<ul class="list">
				{#each recipe.lines as line, i (i)}
					<li>
						<label class="check">
							<input type="checkbox" checked={cook.checked.includes(i)} onchange={(event) => mark(i, event.currentTarget.checked)} />
							<span class={{ struck: cook.checked.includes(i) }}>
								{line.name} — {#if line.to_taste}по вкусу{:else}{line.quantity} {line.unit}{#if line.grams} (≈ {line.grams} г){/if}{/if}{#if line.optional}, по желанию{/if}
							</span>
						</label>
					</li>
				{/each}
			</ul>
			<button type="button" class="btn" onclick={() => (showIngredients = false)}>Закрыть</button>
		</section>
	{/if}
</div>
