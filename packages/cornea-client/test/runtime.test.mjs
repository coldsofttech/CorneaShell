// The runtime wrapper finds window.cornea when it is used, not when it is imported.
import assert from "node:assert/strict";
import { cornea, getCornea, isCorneaError } from "../index.js";

assert.throws(() => getCornea(), /client\.js/);
assert.throws(() => cornea.window, /client\.js/);
assert.equal(isCorneaError(new Error("x")), false);

class CorneaError extends Error {}
const fake = { window: { state: () => "state" }, CorneaError };
globalThis.window = { cornea: fake };

assert.equal(getCornea(), fake);
assert.equal(cornea.window.state(), "state");
assert.equal("window" in cornea, true);
assert.equal(isCorneaError(new CorneaError("x")), true);
assert.equal(isCorneaError(new Error("x")), false);
assert.equal(isCorneaError("text"), false);

console.log("runtime wrapper ok");
