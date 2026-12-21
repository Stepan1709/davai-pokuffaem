import type { Theme } from '#lib/theme.js';

declare global {
	namespace App {
		interface Locals {
			theme: Theme;
		}
	}
}

export {};
