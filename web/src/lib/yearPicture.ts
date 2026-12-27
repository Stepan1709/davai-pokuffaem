/** The picture of a year for stories, drawn by the browser: with its fonts, and nothing is sent anywhere. */
import { dishes } from './format.js';
import type { YearSummary } from './types.js';
import { facts, wrap } from './year.js';

const [WIDTH, HEIGHT, EDGE] = [1080, 1920, 96];
const DISPLAY = "Georgia, 'Times New Roman', serif";
const PLAIN = "system-ui, 'Segoe UI', Roboto, sans-serif";

/** The fruits of the site as an image: a drawing of the page with the gradients it refers to. */
async function fruits(): Promise<HTMLImageElement | null> {
	const art = document.querySelector<SVGSVGElement>('.year-story svg.art-light');
	const defs = document.querySelector('#g-pear')?.closest('defs');
	if (!art || !defs) return null;
	const copy = art.cloneNode(true) as SVGSVGElement;
	copy.prepend(defs.cloneNode(true));
	copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
	copy.setAttribute('width', '800');
	copy.setAttribute('height', '640');
	const image = new Image();
	image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(copy));
	try {
		await image.decode();
		return image;
	} catch {
		return null;
	}
}

export async function drawYear(summary: YearSummary, year: number, name: string, site: string): Promise<Blob> {
	const canvas = document.createElement('canvas');
	[canvas.width, canvas.height] = [WIDTH, HEIGHT];
	const pen = canvas.getContext('2d')!;
	const back = pen.createLinearGradient(0, 0, WIDTH, HEIGHT);
	back.addColorStop(0, '#fff3d6');
	back.addColorStop(1, '#f9c588');
	pen.fillStyle = back;
	pen.fillRect(0, 0, WIDTH, HEIGHT);

	const width = (text: string) => pen.measureText(text).width;
	/** Writes from `y` down and returns where the next line may begin. */
	const write = (text: string, y: number, font: string, color: string, step: number, most = 1) => {
		pen.font = font;
		pen.fillStyle = color;
		for (const line of wrap(text, WIDTH - 2 * EDGE, most, width)) {
			pen.fillText(line, EDGE, y);
			y += step;
		}
		return y;
	};

	let y = write('Год у плиты', 220, `700 92px ${DISPLAY}`, '#6b3d1a', 110);
	y = write(`${year} · ${name}`, y - 10, `500 46px ${PLAIN}`, '#8a5226', 60);
	y = write(dishes(summary.dishes), y + 130, `700 150px ${DISPLAY}`, '#b4530f', 120);
	for (const [label, value] of facts(summary)) {
		y = write(label, y + 20, `500 36px ${PLAIN}`, '#8a5226', 58);
		y = write(value, y, `700 54px ${DISPLAY}`, '#2a1707', 64, 2);
	}
	const image = await fruits();
	if (image) pen.drawImage(image, WIDTH - 560, HEIGHT - 520, 520, 416);
	write(site, HEIGHT - 100, `600 44px ${PLAIN}`, '#6b3d1a', 50);
	return new Promise((resolve, reject) =>
		canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('no picture'))), 'image/png')
	);
}
