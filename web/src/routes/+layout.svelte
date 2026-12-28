<script lang="ts">
	import '../app.css';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { sendInPlace } from '#lib/send.js';
	import favicon from '#lib/assets/favicon.svg';
	import ArtDefs from '#lib/art/ArtDefs.svelte';
	import Backdrop from '#lib/art/Backdrop.svelte';
	import Header from '#lib/components/Header.svelte';
	import Footer from '#lib/components/Footer.svelte';
	import Analytics from '#lib/components/Analytics.svelte';
	import FeedbackPrompt from '#lib/components/FeedbackPrompt.svelte';

	let { data, children } = $props();
	onMount(sendInPlace);
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Давай покуфаем</title>
</svelte:head>

<ArtDefs />
{#if page.route.id?.startsWith('/cook/')}
	{@render children()}
{:else}
	<Backdrop />
	<div class="page">
		<Header session={data.session} theme={data.theme} path={page.url.pathname + page.url.search} />
		{@render children()}
		<Footer analytics={!!data.metrika} />
	</div>
	{#if data.session.user}<FeedbackPrompt />{/if}
{/if}
{#if data.metrika}<Analytics id={data.metrika.id} choice={data.metrika.choice} />{/if}
