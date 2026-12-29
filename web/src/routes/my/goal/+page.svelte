<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import GoalLine from '#lib/components/GoalLine.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { newDishes, PRESETS, progress } from '#lib/goal.js';

	let { data, form } = $props();
	const goal = $derived(data.goals.find((one) => one.year === data.year));
	const others = $derived(data.goals.filter((one) => one.year !== data.year));
	// What is typed; a saved number comes back into the field.
	let typed = $derived(String(goal?.target ?? ''));
	let sure = $state(false);
</script>

<svelte:head><title>Кулинарная цель {data.year} — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="stack" style="max-width: 42rem; margin-inline: auto">
		<section class="card stack">
			<h1>Кулинарная цель {data.year}</h1>
			{#if data.saved && !form}<Notice kind="ok">Цель сохранена.</Notice>{/if}
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
			{#if goal}<GoalLine {goal} own />{:else}<p>Сколько новых блюд попробуете приготовить за год? Каждый рецепт, который вы впервые отметите «Я приготовил», приближает к цели.</p>{/if}
			{#if data.before && !goal}<p class="muted">В {data.year - 1} году вы попробовали {newDishes(data.before)}.</p>{/if}

			<form class="form" method="post" action="?/put">
				<div class="taste-chips">
					{#each PRESETS as [number, words] (number)}
						<button type="button" class={['taste-chip', typed === String(number) && 'yes']} aria-pressed={typed === String(number)} onclick={() => (typed = String(number))}><strong>{number}</strong> {words}</button>
					{/each}
				</div>
				<div class="field">
					<label for="target">Новых блюд за год</label>
					<input id="target" name="target" inputmode="numeric" maxlength="4" required bind:value={typed} style="max-width: 9rem" />
				</div>
				<label class="check"><input type="checkbox" name="hidden" checked={goal?.hidden ?? false} /> <span>Не показывать другим</span></label>
				<p class="muted">Другие видят только «12 из 50», без плана. В закрытом профиле цель видят подписчики.</p>
				<div><button class="btn" type="submit">{goal ? 'Сохранить' : 'Поставить цель'}</button></div>
			</form>
			{#if goal}
				<p class="muted">Цель можно менять в любой момент: план пересчитается с этого дня.</p>
				{#if sure}
					<form class="row" method="post" action="?/drop"><span>Убрать цель? Отметки останутся.</span><button class="btn btn-secondary" type="submit">Да, убрать</button><button class="btn btn-secondary" type="button" onclick={() => (sure = false)}>Нет</button></form>
				{:else}
					<div><button class="link-btn muted" type="button" onclick={() => (sure = true)}>Убрать цель</button></div>
				{/if}
			{/if}
		</section>

		{#each others as one (one.year)}<section class="card"><GoalLine goal={one} own /></section>{/each}

		<section class="card">
			<h2>У тех, на кого вы подписаны</h2>
			{#if data.friends.length}
				<ul class="goal-friends">
					{#each data.friends as friend (friend.face.id)}
						<li>
							<a class="person" href="/u/{friend.face.handle}"><Avatar face={friend.face} size={40} /><span><strong>{friend.face.name}</strong><span class="muted">{friend.count} из {friend.target}</span></span></a>
							<div class="goal-bar" aria-hidden="true"><span class={{ done: friend.count >= friend.target }} style:width="{progress(friend)}%"></span></div>
						</li>
					{/each}
				</ul>
			{:else}
				<p class="muted">Пока никто не поставил цель на {data.year} год. <a href="/people">Найти людей</a></p>
			{/if}
		</section>

		{#if data.latest.length}
			<section class="card">
				<h2>Новые блюда {data.latest_year} года</h2>
				<ul class="goal-dishes">
					{#each data.latest as dish, i (i)}<li>{#if dish.slug}<a href="/recipe/{dish.slug}/">{dish.title}</a>{:else}{dish.title}{/if}</li>{/each}
				</ul>
			</section>
		{/if}
	</div>
</main>
