<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import FlameMark from '#lib/components/FlameMark.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { dayName, inWeeks } from '#lib/format.js';
	import type { Face, Streak } from '#lib/types.js';

	let { data, form } = $props();
	let sure = $state<number | null>(null);

	/** Weeks to the next badge; nothing after the last one. */
	const toBadge = (length: number) => (data.round.find((weeks) => weeks > length) ?? length) - length;

	const details = (streak: Streak) =>
		[
			streak.best > streak.length && `рекорд ${inWeeks(streak.best)}`,
			toBadge(streak.length) && `до значка ${inWeeks(toBadge(streak.length))}`
		]
			.filter(Boolean)
			.map((words) => `· ${words}`)
			.join(' ');

	function says(streak: Streak): string {
		const name = streak.partner.name;
		if (streak.me_done && streak.partner_done) return 'На этой неделе отметились оба. Огонёк горит!';
		if (streak.frozen === 'this') return 'Эта неделя заморожена: серия не погаснет, даже если никто не отметится.';
		const waits = streak.me_done ? `Вы отметились. Теперь очередь: ${name}.` : streak.partner_done ? `${name} уже с блюдом, очередь за вами.` : 'На этой неделе ещё никто не отметился.';
		return streak.at_risk ? `${waits} Неделя заканчивается, серия под угрозой!` : waits;
	}
</script>

<svelte:head><title>Готовим вместе — Давай покуфаем</title></svelte:head>

{#snippet person(face: Face)}
	<a class="person" href="/u/{face.handle}"><Avatar {face} size={44} /><span><strong>{face.name}</strong><span class="muted">@{face.handle}</span></span></a>
{/snippet}
{#snippet act(action: string, id: number, label: string, look = 'btn btn-secondary', week = '')}
	<form method="post" action="?/{action}"><input type="hidden" name="id" value={id} />{#if week}<input type="hidden" name="week" value={week} />{/if}<button class={look} type="submit">{label}</button></form>
{/snippet}

<main class="container stack together-page">
	<div class="page-head"><h1>Готовим вместе</h1></div>
	<p class="muted">Общая серия на двоих. Каждую неделю, с понедельника по воскресенье, каждый хотя бы раз отмечает «Я приготовил» или пишет пост с рецептом. Отметились оба, и огонёк растёт.</p>
	{#if form?.error}<Notice>{form.error}</Notice>{/if}
	{#if !data.confirmed}<Notice kind="info">Подтвердите почту, чтобы начинать серии.</Notice>{/if}

	{#if data.incoming.length}
		<section class="card" aria-labelledby="incoming">
			<h2 id="incoming">Вас зовут</h2>
			<ul class="invitations">
				{#each data.incoming as item (item.id)}
					<li>{@render person(item.person)}<div class="row">{@render act('accept', item.id, 'Принять', 'btn')}{@render act('decline', item.id, 'Отказаться')}</div></li>
				{/each}
			</ul>
		</section>
	{/if}

	{#each data.streaks as streak (streak.id)}
		<section class={['card streak', streak.at_risk && 'risky']} aria-label="Серия: {streak.partner.name}">
			<FlameMark length={streak.length} size={84} />
			<div class="stack">
				{@render person(streak.partner)}
				<p>
					<strong>{streak.length ? `Вместе ${inWeeks(streak.length)}` : streak.best ? 'Серия погасла, начните заново' : 'Серия ещё не началась'}</strong>
					<span class="muted">{details(streak)}</span>
				</p>
				<ul class="week">
					<li class={{ done: streak.me_done }}><Icon name={streak.me_done ? 'done' : 'cross'} /> Вы</li>
					<li class={{ done: streak.partner_done }}><Icon name={streak.partner_done ? 'done' : 'cross'} /> {streak.partner.name}</li>
				</ul>
				<p>{says(streak)}</p>
				{#if streak.frozen === 'next'}<p class="muted">Следующая неделя заморожена.</p>{/if}
				<div class="row">
					{#if streak.can_cheer}{@render act('cheer', streak.id, 'Подбодрить', 'btn')}{/if}
					{#if streak.frozen}
						{@render act('freeze', streak.id, 'Отменить заморозку', undefined, 'off')}
					{:else if streak.length}
						{#if streak.can_freeze}{@render act('freeze', streak.id, 'Заморозить эту неделю', undefined, 'this')}{/if}
						{#if streak.can_freeze_next}{@render act('freeze', streak.id, 'Заморозить следующую', undefined, 'next')}{/if}
						{#if !streak.can_freeze_next && streak.freeze_from}<span class="muted">Заморозить снова можно с {dayName(streak.freeze_from)}.</span>{/if}
					{/if}
					{#if sure === streak.id}
						<span>Завершить серию насовсем? Значки останутся.</span>
						{@render act('end', streak.id, 'Да, завершить', 'btn btn-danger')}
						<button class="btn btn-secondary" type="button" onclick={() => (sure = null)}>Нет</button>
					{:else}
						<button class="link-btn muted" type="button" onclick={() => (sure = streak.id)}>Завершить серию</button>
					{/if}
				</div>
			</div>
		</section>
	{/each}

	<section class="card" aria-labelledby="new-streak">
		<h2 id="new-streak">{data.streaks.length ? 'Позвать ещё кого-нибудь' : 'Начать серию'}</h2>
		{#if data.friends.length}
			<ul class="invitations">
				{#each data.friends as friend (friend.id)}
					<li>{@render person(friend)}{#if data.confirmed}<form method="post" action="?/invite"><input type="hidden" name="handle" value={friend.handle} /><button class="btn btn-secondary" type="submit">Позвать</button></form>{/if}</li>
				{/each}
			</ul>
		{:else}
			<p class="muted">Звать можно тех, на кого вы подписаны и кто подписан на вас. {data.streaks.length || data.outgoing.length ? 'Больше таких пока нет.' : 'Пока таких нет.'} <a href="/people">Найти людей</a></p>
		{/if}
	</section>

	{#if data.outgoing.length}
		<section class="card" aria-labelledby="outgoing">
			<h2 id="outgoing">Ждём ответа</h2>
			<ul class="invitations">
				{#each data.outgoing as item (item.id)}<li>{@render person(item.person)}{@render act('decline', item.id, 'Отозвать')}</li>{/each}
			</ul>
		</section>
	{/if}
	<p class="muted">Значки приходят за {data.round.join(', ')} недели подряд. Замораживать серию можно на неделю раз в 12 недель. Одновременно можно вести до 10 серий.</p>
</main>
