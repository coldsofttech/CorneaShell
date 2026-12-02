// A thin wrapper over `window.cornea`, which Cornea serves at /api/client.js. It adds no code of
// its own to the calls: it only finds the object, so TypeScript and bundlers can import it.

export function getCornea() {
  if (typeof window === "undefined" || !window.cornea) {
    throw new Error(
      'window.cornea is not defined. Add <script src="/api/client.js"></script> to your page.',
    );
  }
  return window.cornea;
}

export const cornea = new Proxy(
  {},
  {
    get: (_target, property) => getCornea()[property],
    has: (_target, property) => property in getCornea(),
  },
);

export function isCorneaError(error) {
  return typeof window !== "undefined" && Boolean(window.cornea) && error instanceof window.cornea.CorneaError;
}
