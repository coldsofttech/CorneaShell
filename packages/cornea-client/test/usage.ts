// Type checks for the package: this file must compile (`npm test`), and every
// `@ts-expect-error` line must be an error.
import { cornea, CorneaError, isCorneaError, getCornea } from "../index";
import type { WindowState } from "../index";

declare module "../index" {
  interface CorneaActions {
    pick_report: { args: { year: number }; result: { path: string } };
  }
  interface CorneaEvents {
    "export-done": { rows: number };
  }
}

async function main(): Promise<void> {
  const state: WindowState = await cornea.window.state();
  const title: string = state.title;
  const maximized: boolean = state.maximized;
  await cornea.window.minimize();
  const closed = await cornea.window.close({ force: true });
  const blocked: boolean | undefined = closed.blocked;

  const folder: string | null = await cornea.call("choose_folder");
  const files: string[] | null = await cornea.call("choose_file", { multiple: true });
  const info = await cornea.call("platform_info");
  const webview2: string | null = info.webview2;
  const opened: boolean = (await cornea.call("open_external", { url: "https://x.org" })).opened;

  // An action of your own, typed by merging into CorneaActions...
  const report: { path: string } = await cornea.call("pick_report", { year: 2026 });
  // ...and an unregistered one is still allowed; its result is unknown until you narrow it.
  const other: unknown = await cornea.call("something_else", { a: 1 });

  const stop: () => void = cornea.on("drop", (detail) => {
    const paths: string[] = detail.paths;
    void paths;
  });
  cornea.on("export-done", (detail) => void detail.rows);
  cornea.on("custom", (detail: unknown) => void detail);
  stop();

  try {
    await cornea.call("choose_folder");
  } catch (error) {
    if (isCorneaError(error)) {
      const status: number = error.status;
      const unavailable: boolean = error.unavailable;
      void status;
      void unavailable;
    }
    if (error instanceof CorneaError) {
      void error.message;
    }
  }

  const same: typeof cornea = getCornea();
  void [title, maximized, blocked, folder, files, webview2, opened, report, other, same];

  // @ts-expect-error - open_external needs its arguments
  await cornea.call("open_external");
  // @ts-expect-error - open_external needs a url
  await cornea.call("open_external", {});
  // @ts-expect-error - the url must be a string
  await cornea.call("open_external", { url: 5 });
  // @ts-expect-error - the title must be a string
  await cornea.window.setTitle(5);
  // @ts-expect-error - the drop event carries paths, not files
  cornea.on("drop", (detail) => void detail.files);
  // @ts-expect-error - closeGuard needs a boolean
  await cornea.closeGuard("yes");
}

void main;
