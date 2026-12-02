# @coldsofttech/cornea-client

TypeScript types, and a tiny import, for `window.cornea`: the script that [Cornea Shell](https://github.com/coldsofttech/CorneaShell) serves at `/api/client.js`.

The package adds no code to the calls. Cornea serves the real client from your app's own address, and this package only tells TypeScript what it defines.

## Use it

Load the script in your page, then import the typed object:

```html
<script src="/api/client.js"></script>
```

```ts
import { cornea, isCorneaError } from "@coldsofttech/cornea-client";

const state = await cornea.window.state();           // WindowState
const folder = await cornea.call("choose_folder");   // string | null
cornea.on("drop", (detail) => console.log(detail.paths));

try {
  await cornea.call("open_external", { url: "https://example.com" });
} catch (error) {
  if (isCorneaError(error) && error.unavailable) {
    // not available here, for example no window
  }
}
```

`cornea` is looked up when you use it, so importing it before the script has loaded is fine. If you use `window.cornea` directly, add `"types": ["@coldsofttech/cornea-client"]` to your `tsconfig.json`, or `import "@coldsofttech/cornea-client"` once, and `window.cornea` and a global `cornea` are typed.

## Without npm

The same types ship with the Python package, as `cornea/core/cornea.d.ts`. Copy or reference that file.

## Typing your own actions and events

Merge into `CorneaActions` for the native actions you register with `@shell.action`, and into `CorneaEvents` for the events you send with `shell.notify()`:

```ts
declare module "@coldsofttech/cornea-client" {
  interface CorneaActions {
    pick_report: { args: { year: number }; result: { path: string } };
  }
  interface CorneaEvents {
    "export-done": { rows: number };
  }
}

const report = await cornea.call("pick_report", { year: 2026 }); // { path: string }
cornea.on("export-done", (detail) => console.log(detail.rows));
```

Any action you have not described takes an object and returns `unknown`.

## Development

The one source of the types is `cornea.d.ts` in this folder; after changing it run `uv run python scripts/gen_types.py` in the repository to refresh the copy in the Python package. `npm test` type-checks `test/usage.ts` (its `@ts-expect-error` lines must fail to compile) and runs the wrapper's runtime test.
