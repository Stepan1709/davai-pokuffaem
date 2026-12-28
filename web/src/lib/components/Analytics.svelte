<script lang="ts">
	/**
	 * Asks whether the use of the site may be studied and, when it may, tells Metrica what is
	 * opened and done. Both answers are equally easy; the footer asks again (the event below).
	 */
	import { onMount } from 'svelte';
	import { afterNavigate, beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { choose, goal, mustReload, sent, stop, visit, type Choice } from '#lib/metrika.js';

	let { id, choice: given }: { id: string; choice: Choice } = $props();
	const first = () => given;
	let choice = $state<Choice>(first());
	let asking = $state(first() === null);
	/** Shown inside a page of Metrica (nobody else may): the map of clicks needs the counter there. */
	let framed = false;
	const allowed = () => framed || choice === 'yes';
	let leaving = false;

	beforeNavigate((move) => {
		if (!move.to || move.willUnload || !mustReload(move.to.route.id, move.to.url)) return;
		if (move.type === 'popstate') {
			// The way back cannot be turned into a new page without losing the places passed.
			stop();
			leaving = true;
			return;
		}
		move.cancel();
		location.assign(move.to.url.href);
	});
	afterNavigate((move) => {
		if (leaving) return location.reload();
		if (move.type === 'enter') framed = window.top !== window.self;
		if (framed) asking = false;
		if (allowed()) opened(move.from?.url ?? null);
	});

	function opened(from: URL | null) {
		const route = page.route.id;
		visit(id, route, new URL(page.url.href), from);
		if (page.status >= 400) goal('page_error', { status: page.status });
		if (route === '/catalog' && page.url.searchParams.has('q') && !document.querySelector('.catalog-results .dish')) goal('search_empty');
		if (route === '/auth/pending' && sessionStorage.getItem('registering')) {
			sessionStorage.removeItem('registering');
			goal('register_done');
		}
	}

	function answer(value: 'yes' | 'no') {
		const had = choice === 'yes';
		choice = value;
		asking = false;
		choose(value);
		// The script that is already on the page goes away only with the page.
		if (value === 'no' && had) location.reload();
		else if (value === 'yes' && !had) opened(null);
	}

	onMount(() => {
		const submitted = (event: SubmitEvent) => {
			const form = event.target as HTMLFormElement;
			const name = sent(page.route.id, event.submitter?.getAttribute('formaction') ?? form.getAttribute('action'));
			if (!name || !allowed()) return;
			if (name === 'register_send') sessionStorage.setItem('registering', '1');
			goal(name);
		};
		const clicked = (event: MouseEvent) => {
			const name = (event.target as Element).closest?.('[data-goal]')?.getAttribute('data-goal');
			if (name) goal(name);
		};
		const ask = () => (asking = true);
		document.addEventListener('submit', submitted, true);
		document.addEventListener('click', clicked, true);
		addEventListener('analytics:ask', ask);
		return () => {
			document.removeEventListener('submit', submitted, true);
			document.removeEventListener('click', clicked, true);
			removeEventListener('analytics:ask', ask);
		};
	});
</script>

{#if asking && !page.route.id?.startsWith('/cook/')}
	<section class="analytics" aria-label="Согласие на аналитику">
		<p>
			<strong>Поможете сделать сайт удобнее?</strong> С вашего согласия Яндекс Метрика запишет, какие страницы вы открываете и куда нажимаете.
			Анкету, аккаунт, уведомления и содержимое личных списков не записываем. <a href="/policy#analytics">Подробнее</a>
		</p>
		<div class="row">
			<button class="btn" type="button" onclick={() => answer('yes')}>Разрешить</button>
			<button class="btn" type="button" onclick={() => answer('no')}>Не разрешать</button>
		</div>
		{#if choice}<p class="muted">Сейчас: {choice === 'yes' ? 'разрешено' : 'не разрешено'}.</p>{/if}
	</section>
{/if}
