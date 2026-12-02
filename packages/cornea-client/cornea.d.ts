/**
 * Types for `window.cornea`, the script Cornea serves at `/api/client.js`.
 *
 * Load the script in your page (`<script src="/api/client.js"></script>`) and these types describe
 * what it defines. They are shipped with the Python package (`cornea/core/cornea.d.ts`) and in the
 * npm package `@coldsofttech/cornea-client`.
 *
 * Type your own native actions by merging into `CorneaActions`, and your own events by merging
 * into `CorneaEvents`:
 *
 * ```ts
 * declare module "@coldsofttech/cornea-client" {
 *   interface CorneaActions {
 *     pick_report: { args: { year: number }; result: { path: string } };
 *   }
 * }
 * ```
 */

/** The result of a window control that has nothing to report. */
export interface OkResult {
  ok: true;
}

/** The result of `close()`: `blocked` means the app is holding the window open. */
export interface CloseResult {
  ok: boolean;
  blocked?: boolean;
}

/** The result of `closeGuard()`. */
export interface GuardResult {
  ok: true;
  enabled: boolean;
}

/** What `cornea.window.state()` answers. */
export interface WindowState {
  title: string;
  maximized: boolean;
  minimized: boolean;
  closed: boolean;
  frameless: boolean;
}

/** A call that did not work. */
export declare class CorneaError extends Error {
  readonly name: "CorneaError";
  /** The HTTP status of the answer. */
  readonly status: number;
  /** True when the action is not available here, for example a dialog without a window. */
  readonly unavailable: boolean;
  constructor(message: string, status: number, unavailable?: boolean);
}

/** Options for `cornea.window.close()`. */
export interface CloseOptions {
  /** Close even if the app holds the window open. */
  force?: boolean;
}

/** The window controls. */
export interface CorneaWindow {
  state(): Promise<WindowState>;
  minimize(): Promise<OkResult>;
  maximize(): Promise<OkResult>;
  restore(): Promise<OkResult>;
  /** Resolves `{ ok: false, blocked: true }` if the app holds the window open. */
  close(options?: CloseOptions): Promise<CloseResult>;
  setTitle(title: string): Promise<OkResult>;
}

/** The system, as `platform_info` describes it. */
export interface PlatformInfo {
  platform: string;
  release: string;
  version: string;
  python: string;
  cornea: string;
  /** The WebView2 runtime version, or `null` away from Windows. */
  webview2: string | null;
  /** Whether a window exists (false under `cornea serve`). */
  window: boolean;
}

/**
 * The native actions, each with the arguments it takes and what it returns. Merge into this
 * interface to type your own (see the top of this file). The names of the arguments are the
 * Python parameters' names.
 */
export interface CorneaActions {
  /** A folder dialog. `null` when cancelled. */
  choose_folder: { args: { directory?: string }; result: string | null };
  /** An open dialog. A list of files, or `null` when cancelled. */
  choose_file: {
    args: { directory?: string; file_types?: string[]; multiple?: boolean };
    result: string[] | null;
  };
  /** A save dialog. The chosen path, or `null`; nothing is written. */
  save_file: {
    args: { directory?: string; filename?: string; file_types?: string[] };
    result: string | null;
  };
  /** Open an http, https or mailto address in the system's own program. */
  open_external: { args: { url: string }; result: { opened: boolean } };
  platform_info: { args: Record<string, never>; result: PlatformInfo };
  /** Needs `--open-files`. */
  open_file: { args: { path: string }; result: { opened: boolean } };
  /** Needs `--open-files`. */
  reveal: { args: { path: string }; result: { shown: boolean } };
  /** Needs `--notifications`. */
  show_notification: {
    args: { title: string; message: string; notification_id?: string };
    result: { shown: boolean };
  };
}

/**
 * The events the host sends, by name (without the `cornea:` prefix), and what each carries in its
 * `detail`. Merge into this interface to type the events you send with `shell.notify()`.
 */
export interface CorneaEvents {
  /** Closing was held back by `close_guard` or `cornea.closeGuard(true)`. */
  "close-blocked": null;
  /** Files were dropped on the window (needs `--drop-files`). */
  drop: { paths: string[] };
  /** A notification was clicked. */
  "notification-click": { id: string | null };
}

/** The arguments of the action `K`: typed for the ones in `CorneaActions`, else any object. */
export type ActionArgs<K extends string> = K extends keyof CorneaActions
  ? CorneaActions[K]["args"]
  : Record<string, unknown>;

/** What the action `K` returns: typed for the ones in `CorneaActions`, else `unknown`. */
export type ActionResult<K extends string> = K extends keyof CorneaActions
  ? CorneaActions[K]["result"]
  : unknown;

/** The `detail` of the event `K`: typed for the ones in `CorneaEvents`, else `unknown`. */
export type EventDetail<K extends string> = K extends keyof CorneaEvents
  ? CorneaEvents[K]
  : unknown;

/** `window.cornea`. */
export interface Cornea {
  window: CorneaWindow;
  /**
   * Run a native action. Rejects with a `CorneaError` when the action is unknown or switched off,
   * its arguments are wrong, or it is not available here. The arguments and the result are typed
   * for the actions in `CorneaActions`; any other action takes an object and returns `unknown`.
   */
  call<K extends string>(
    action: K,
    ...args: {} extends ActionArgs<K> ? [args?: ActionArgs<K>] : [args: ActionArgs<K>]
  ): Promise<ActionResult<K>>;
  /** The names of the actions this page may call. */
  actions(): Promise<string[]>;
  /** Hold the window open while the page is busy (`true`), or let it close (`false`). */
  closeGuard(enabled: boolean): Promise<GuardResult>;
  /**
   * Listen for an event from the host (its name without the `cornea:` prefix). The handler gets the
   * event's `detail`, typed for the events in `CorneaEvents` and `unknown` for any other. Returns a
   * function that stops listening.
   */
  on<K extends string>(
    name: K,
    handler: (detail: EventDetail<K>, event: CustomEvent<EventDetail<K>>) => void,
  ): () => void;
  /** The error class that failed calls reject with. */
  readonly CorneaError: typeof CorneaError;
}

declare global {
  interface Window {
    /** Defined by `/api/client.js`. */
    cornea: Cornea;
  }
  // eslint-disable-next-line no-var
  var cornea: Cornea;
}
