import type { Cornea, CorneaError } from "./cornea";

export * from "./cornea";

/** `window.cornea`, looked up when you use it, so importing this before the script loads is fine. */
export declare const cornea: Cornea;

/** `window.cornea`. Throws if `/api/client.js` has not been loaded. */
export declare function getCornea(): Cornea;

/** Whether `error` is a `CorneaError` thrown by a failed call. */
export declare function isCorneaError(error: unknown): error is CorneaError;
