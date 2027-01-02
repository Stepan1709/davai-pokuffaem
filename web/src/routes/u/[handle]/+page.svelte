<script lang="ts">
	import Awards from '#lib/components/Awards.svelte';
	import Avatar from '#lib/components/Avatar.svelte';
	import BoardList from '#lib/components/BoardList.svelte';
	import TopList from '#lib/components/TopList.svelte';
	import GoalLine from '#lib/components/GoalLine.svelte';
	import CookingStats from '#lib/components/CookingStats.svelte';
	import Together from '#lib/components/Together.svelte';
	import RecipeCard from '#lib/components/RecipeCard.svelte';

	import Notice from '#lib/components/Notice.svelte';
	import PostCard from '#lib/components/PostCard.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import ReportDialog from '#lib/components/ReportDialog.svelte';

	import { inDays, num } from '#lib/format.js';

	let { data, form } = $props();
	let reporting = $state(false);
	const person = $derived(data.person);
	const user = $derived(data.session.user);
</script>

<svelte:head><title>{person.name} (@{person.handle}) — Давай покуфаем</title></svelte:head>

<main class="container stack">
	{#if form?.invited}<Notice kind="ok">Приглашение отправлено. Ответ появится в разделе <a href="/my/together">«Готовим вместе»</a>.</Notice>{/if}
	{#if data.reported}<Notice kind="ok">Жалоба отправлена. Спасибо!</Notice>{/if}
	{#if data.hidden}<Notice kind="info">Профиль скрыт после жалоб и ждёт решения модератора: пока видно только ник.</Notice>{/if}
	<section class="card profile-head">
		{#if data.can_report}
			<div class="card-corner"><MoreMenu label="Действия с профилем" items={[['Пожаловаться', () => (reporting = true)]]} /></div>
		{/if}
		<Avatar face={person} size={112} />
		<div class="stack profile-text">
			<div>
				<h1>{person.name}</h1>
				<p class="muted">@{person.handle}{#if data.closed} · закрытый профиль{/if}</p>
			</div>
			{#if data.bio}<p class="profile-bio">{data.bio}</p>{/if}
			<div class="meta profile-counts">
				<span>Рецептов: {data.recipe_count}</span>
				{#if data.alike !== null}<span class="ym-hide-content"><strong>Совпадение вкусов {data.alike}%</strong></span>{/if}
				{#if data.open}
					<a href="/u/{person.handle}/followers">Подписчиков: {data.counts.followers}</a>
					<a href="/u/{person.handle}/following">Подписок: {data.counts.following}</a>
				{:else}
					<span>Подписчиков: {data.counts.followers}</span>
					<span>Подписок: {data.counts.following}</span>
				{/if}
			</div>
			{#if data.visits && data.visits.best > 1}
				<p class="muted visits">Вы с нами {inDays(data.visits.length)} подряд{#if data.visits.best > data.visits.length}, рекорд {num(data.visits.best)}{/if}. <small>Это видите только вы.</small></p>
			{/if}
			{#if form?.error}<Notice>{form.error}</Notice>{/if}
			<div class="row">
				{#if data.own}
					<a class="btn btn-secondary" href="/settings">Настроить профиль</a>
					{#if user?.year.latest}<a class="btn btn-secondary" href="/my/year">Год у плиты {user.year.latest}</a>{/if}
					{#if data.closed}<a class="btn btn-secondary" href="/my/requests">Заявки на подписку</a>{/if}
				{:else if !user}
					<a class="btn" href="/auth/login?next=/u/{person.handle}">Войдите, чтобы подписаться</a>
				{:else if data.follow === 'active'}
					{#if data.may_invite}<form method="post" action="?/together"><button class="btn" type="submit">Готовить вместе</button></form>{/if}
					<form method="post" action="?/unfollow"><button class="btn btn-secondary" type="submit">Отписаться</button></form>
				{:else if data.follow === 'pending'}
					<form method="post" action="?/unfollow"><button class="btn btn-secondary" type="submit">Отменить заявку</button></form>
					<span class="muted">Ждём, когда автор примет заявку.</span>
				{:else if user.confirmed}
					<form method="post" action="?/follow">
						<button class="btn" type="submit">{data.closed ? 'Попросить подписку' : 'Подписаться'}</button>
					</form>
				{:else}
					<span class="muted">Подтвердите почту, чтобы подписываться.</span>
				{/if}
			</div>
		</div>
	</section>

	<Awards goals={data.goals_reached} awards={data.awards} badges={data.badges} streaks={data.streak_badges} weeks={data.cooking_streak?.badge ?? null} progress={data.progress} />
	{#if data.own}
		<section class="card stack" aria-label="Кулинарная цель">
			{#each data.own_goals as goal (goal.year)}<GoalLine {goal} own />{/each}
			{#if data.own_goals.some((goal) => goal.year === data.goal_year)}
				<p><a href="/my/goal">Изменить цель и посмотреть, как у друзей</a></p>
			{:else}
				<div class="row" style="align-items: center"><span>Сколько новых блюд попробуете в {data.goal_year} году?</span><a class="btn btn-secondary" href="/my/goal">Поставить цель</a></div>
			{/if}
		</section>
	{:else if data.goal}
		<section class="card" aria-label="Кулинарная цель"><GoalLine goal={data.goal} /></section>
	{/if}
	{#if data.tops.length}
		<section class="card" aria-labelledby="tops-title">
			<h2 id="tops-title">{data.own ? 'Мой топ' : 'Топ блюд'}</h2>
			{#each data.tops as top (top.code)}
				{#if data.tops.length > 1 || top.code !== 'dishes'}<h3>{top.title}</h3>{/if}
				<TopList {top} />
			{/each}
			{#if data.own}<p class="muted">{data.top_shown ? 'Это видно в вашем профиле.' : 'Это видите только вы.'} <a href="/my/top">{data.top_shown ? 'Настроить' : 'Показать другим'}</a></p>{/if}
		</section>
	{/if}
	<Together streaks={data.streaks} own={data.own} />
	{#if data.cooking_streak || data.cooking?.dishes || data.own}<CookingStats cooking={data.cooking} streak={data.cooking_streak} own={data.own} />{/if}

	{#if data.boards.length}
		<h2>Доски</h2>
		<BoardList boards={data.boards} />
	{/if}

	<div class="row profile-section-head">
		<h2>Посты</h2>
		{#if data.own}<a class="btn" href="/posts/new">Написать пост</a>{/if}
	</div>
	{#if !data.open}
		<p class="muted">Профиль закрыт: посты видят подписчики, которых принял автор.</p>
	{:else if data.posts.length}
		<div class="stack posts">
			{#each data.posts as post (post.id)}<PostCard {post} signedIn={!!data.session.user} reasons={data.post_reasons} />{/each}
		</div>
	{:else}
		<p class="muted">Постов пока нет.</p>
	{/if}

	<h2>Рецепты</h2>
	{#if data.cards.length}
		<div class="grid">
			{#each data.cards as card (card.slug)}<RecipeCard {card} />{/each}
		</div>
		{#if data.next_cursor}
			<p><a class="btn btn-secondary" href="?cursor={encodeURIComponent(data.next_cursor)}">Показать ещё</a></p>
		{/if}
	{:else}
		<p class="muted">Здесь пока нет рецептов.</p>
	{/if}
	{#if data.can_report}<ReportDialog bind:open={reporting} reasons={data.report_reasons} what="профиль" action="?/report" />{/if}
</main>
