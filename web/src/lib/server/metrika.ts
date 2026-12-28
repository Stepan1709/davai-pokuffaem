import { parseId } from '#lib/metrika.js';

/** The number of the counter; empty means that there is neither a counter nor a question about it. */
export const METRIKA_ID = parseId(process.env.METRIKA_ID?.trim());
