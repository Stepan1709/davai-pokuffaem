<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Notice from '#lib/components/Notice.svelte';
	import { plural } from '#lib/format.js';

	let { data, form } = $props();
	const next = $derived('?next=' + encodeURIComponent(data.here));
</script>

<svelte:head>
	<title>Приглашение на доску «{data.title}» — Давай покуфаем</title>
	<meta name="robots" content="noindex" />
	<meta property="og:title" content="Доска «{data.title}»" />
	<meta property="og:description" content="{data.owner.name} зовёт собирать рецепты вместе" />
</svelte:head>

<main class="container">
	<section class="card narrow stack board-join" style="margin-inline: auto">
		<Avatar face={data.owner} size={72} />
		<p class="muted">{data.owner.name} (@{data.owner.handle}) зовёт вас на доску</p>
		<h1>{data.title}</h1>
		<p>Собирайте рецепты вместе и голосуйте за самые желанные. Уже на доске: {plural(data.count, 'участник', 'участника', 'участников')}.</p>
		{#if form?.error}<Notice>{form.error}</Notice>{/if}
		{#if data.confirmed}
			<form method="post" data-reload><button class="btn" type="submit">Вступить</button></form>
		{:else if data.signedIn}
			<p>Осталось подтвердить почту: откройте ссылку из письма, и мы вернём вас сюда.</p>
			<a class="btn" href="/auth/pending">Письмо не пришло</a>
		{:else}
			<div class="row">
				<a class="btn" href="/auth/register{next}">Зарегистрироваться</a>
				<a class="btn btn-secondary" href="/auth/login{next}">Войти</a>
			</div>
			<p class="muted">После входа вернём вас сюда, и вы сможете вступить.</p>
		{/if}
	</section>
</main>
