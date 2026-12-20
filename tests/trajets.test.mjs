import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

class Element {
    constructor() {
        this.dataset = {};
        this.listeners = new Map();
        this.textContent = "";
        this.open = false;
    }

    addEventListener(type, listener) {
        this.listeners.set(type, listener);
    }

    showModal() {
        this.open = true;
    }
}

const dialog = new Element();
const form = new Element();
const name = new Element();
const button = new Element();
button.dataset.action = "/api/trajets/14/supprimer";
button.dataset.name = "Route du Nord";
const elements = new Map([
    ["delete-trajet-dialog", dialog],
    ["delete-trajet-form", form],
    ["delete-trajet-name", name],
]);
const context = vm.createContext({
    document: {
        getElementById: (id) => elements.get(id) ?? null,
        querySelectorAll: (selector) => (
            selector === "[data-delete-trajet]" ? [button] : []
        ),
    },
});
const source = await readFile(
    new URL("../static/trajets.js", import.meta.url),
    "utf8",
);

vm.runInContext(source, context);
button.listeners.get("click")();

assert.equal(dialog.open, true);
assert.equal(form.action, "/api/trajets/14/supprimer");
assert.equal(name.textContent, "Route du Nord");

console.log("Draft route deletion confirmation tests passed.");
