import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

class Element {
    constructor() {
        this.dataset = {};
        this.hidden = false;
        this.disabled = false;
        this.value = "";
        this.textContent = "";
        this.max = "";
        this.listeners = new Map();
    }

    addEventListener(type, listener) {
        const listeners = this.listeners.get(type) ?? [];
        listeners.push(listener);
        this.listeners.set(type, listeners);
    }

    setAttribute(name, value) {
        this.attributes ??= new Map();
        this.attributes.set(name, value);
    }

    async emit(type, event = {}) {
        for (const listener of this.listeners.get(type) ?? []) {
            await listener({ preventDefault() {}, ...event });
        }
    }
}

const elements = new Map();
let fetchHandler = async (url, options) => {
    const request = JSON.parse(options.body);
    return {
        ok: true,
        status: 200,
        json: async () => ({
            id: Number(url.match(/\/(\d+)\/position$/)[1]),
            nom: "Ba",
            matricule: "121",
            ...request
        })
    };
};
const context = vm.createContext({
    HTMLElement: Element,
    fetch: (...args) => fetchHandler(...args)
});
const source = await readFile(
    new URL("../static/character-movement.js", import.meta.url),
    "utf8"
);
const module = new vm.SourceTextModule(source, { context });
await module.link(() => {
    throw new Error("character-movement.js must not import modules");
});
await module.evaluate();

function createPanel(canMove = true) {
    const panel = new Element();
    panel.dataset.canMove = String(canMove);
    const status = new Element();
    const open = canMove ? new Element() : null;
    const menu = canMove ? new Element() : null;
    const title = canMove ? new Element() : null;
    const close = canMove ? new Element() : null;
    const form = canMove ? new Element() : null;
    const x = canMove ? new Element() : null;
    const y = canMove ? new Element() : null;
    const plan = canMove ? new Element() : null;
    const submit = canMove ? new Element() : null;
    if (plan) {
        plan.options = [
            { value: "terres_neutres", dataset: { width: "10", height: "8" } },
            { value: "paradis", dataset: { width: "6", height: "5" } }
        ];
        plan.value = "terres_neutres";
    }
    if (form) {
        form.querySelector = (selector) => (
            selector === 'button[type="submit"]' ? submit : null
        );
    }
    const selectors = new Map([
        ["#character-movement-open", open],
        ["#character-movement-menu", menu],
        ["#character-movement-title", title],
        ["#character-movement-close", close],
        ["#character-movement-status", status],
        ["#character-movement-form", form],
        ["#character-movement-x", x],
        ["#character-movement-y", y],
        ["#character-movement-plan", plan],
    ]);
    panel.querySelector = (selector) => selectors.get(selector) ?? null;
    elements.set("current", {
        panel,
        status,
        open,
        menu,
        title,
        close,
        form,
        x,
        y,
        plan,
        submit
    });
    return panel;
}

const character = {
    id: 7,
    nom: "Ba",
    matricule: "121",
    x: 1,
    y: 2,
    image_url: "/portrait.png"
};
let currentMapCode = "terres_neutres";
let charactersByCell = new Map();
let savedMoves = [];

function createMovement(canMove = true) {
    const panel = createPanel(canMove);
    return module.namespace.createCharacterMovement(panel, {
        getCurrentMapCode: () => currentMapCode,
        getCharactersByCell: () => charactersByCell,
        onCharacterMoved: (next, previous) => {
            savedMoves.push({ next, previous });
        }
    });
}

function flushPendingRequest() {
    return new Promise((resolve) => setImmediate(resolve));
}

let requests = [];
let movement = createMovement();
let controls = elements.get("current");
assert.equal(controls.panel.hidden, true);
movement.setSelectedCharacter(null);
assert.equal(controls.panel.hidden, true);
movement.setSelectedCharacter(character);
assert.equal(controls.panel.hidden, false);
assert.equal(controls.open.hidden, false);
assert.equal(controls.menu.hidden, true);
assert.equal(controls.title.textContent, "Déplacer un personnage : Ba [121]");
assert.equal(controls.open.attributes.get("aria-expanded"), "false");
assert.equal(controls.x.value, "1");
assert.equal(controls.y.value, "2");

const anotherCharacter = {
    ...character,
    id: 8,
    nom: "Cy",
    matricule: "204",
    x: 3,
    y: 4
};
await controls.open.emit("click");
assert.equal(controls.open.hidden, true);
assert.equal(controls.menu.hidden, false);
assert.equal(controls.form.hidden, false);
assert.equal(controls.x.disabled, false);
assert.equal(controls.open.attributes.get("aria-expanded"), "true");
assert.equal(movement.handleDestinationClick({ x: 1, y: 2 }), true);
assert.match(controls.status.textContent, /case actuelle est occupée/);
movement.setSelectedCharacter(anotherCharacter);
assert.equal(controls.title.textContent, "Déplacer un personnage : Cy [204]");
assert.equal(controls.x.value, "3");
assert.equal(movement.handleDestinationClick({ x: 3, y: 4 }), true);
movement.setSelectedCharacter(character);
assert.equal(controls.title.textContent, "Déplacer un personnage : Ba [121]");
assert.equal(controls.x.value, "1");
await controls.close.emit("click");
assert.equal(controls.open.hidden, false);
assert.equal(controls.menu.hidden, true);
assert.equal(movement.handleDestinationClick({ x: 2, y: 3 }), false);

await controls.open.emit("click");
assert.equal(movement.handleDestinationClick(null), true);

fetchHandler = async (url, options) => {
    assert.equal(movement.isSaving(), true);
    requests.push({ url, options });
    const request = JSON.parse(options.body);
    return {
        ok: true,
        status: 200,
        json: async () => ({
            id: 7,
            nom: "Ba",
            matricule: "121",
            ...request
        })
    };
};
assert.equal(movement.handleDestinationClick({ x: 2, y: 3 }), true);
await flushPendingRequest();
assert.equal(movement.isSaving(), false);
assert.equal(requests.length, 1);
assert.equal(requests[0].options.method, "PATCH");
assert.deepEqual(JSON.parse(requests[0].options.body), {
    x: 2,
    y: 3,
    plan: "terres_neutres"
});
assert.equal(controls.open.hidden, false);
assert.equal(controls.menu.hidden, true);
assert.equal(controls.x.value, "2");
assert.equal(controls.y.value, "3");
assert.equal(savedMoves.at(-1).next.plan, "terres_neutres");
assert.equal(movement.handleDestinationClick({ x: 4, y: 4 }), false);

charactersByCell = new Map([["4;4", { id: 8 }]]);
await controls.open.emit("click");
assert.equal(movement.handleDestinationClick({ x: 4, y: 4 }), true);
assert.equal(requests.length, 1);
assert.match(controls.status.textContent, /déjà occupée/);
assert.equal(controls.menu.hidden, false);
await controls.close.emit("click");

fetchHandler = async () => ({
    ok: false,
    status: 409,
    json: async () => ({ detail: "Cette case est déjà occupée." })
});
await controls.open.emit("click");
assert.equal(movement.handleDestinationClick({ x: 5, y: 4 }), true);
await flushPendingRequest();
assert.equal(controls.menu.hidden, false);
assert.equal(controls.x.value, "2");
assert.match(controls.status.textContent, /Cette case est déjà occupée/);
await controls.close.emit("click");

charactersByCell = new Map();
await controls.plan.emit("change");
await controls.open.emit("click");
controls.plan.value = "paradis";
controls.x.value = "2";
controls.y.value = "3";
fetchHandler = async (url, options) => {
    requests.push({ url, options });
    const request = JSON.parse(options.body);
    return {
        ok: true,
        status: 200,
        json: async () => ({
            id: 7,
            nom: "Ba",
            matricule: "121",
            ...request
        })
    };
};
await controls.form.emit("submit");
await flushPendingRequest();
assert.deepEqual(JSON.parse(requests.at(-1).options.body), {
    x: 2,
    y: 3,
    plan: "paradis"
});
assert.equal(controls.plan.value, "paradis");
assert.equal(savedMoves.at(-1).next.plan, "paradis");
assert.equal(controls.menu.hidden, true);

await controls.open.emit("click");
controls.x.value = "6";
await controls.form.emit("submit");
assert.match(controls.status.textContent, /coordonnées entières valides/);
assert.equal(requests.length, 2);

movement.setEnabled(false);
assert.equal(controls.panel.hidden, true);
assert.equal(movement.handleDestinationClick({ x: 4, y: 4 }), false);
movement.setEnabled(true);
assert.equal(controls.panel.hidden, false);
assert.equal(controls.menu.hidden, true);
assert.equal(movement.handleDestinationClick({ x: 4, y: 4 }), false);

const readOnlyMovement = createMovement(false);
const readOnlyControls = elements.get("current");
readOnlyMovement.setSelectedCharacter(character);
assert.equal(readOnlyControls.panel.hidden, false);
assert.match(
    readOnlyControls.status.textContent,
    /réservé aux administrateurs/
);
readOnlyMovement.setEnabled(false);
assert.equal(readOnlyControls.panel.hidden, true);

console.log("Character movement UI, selection, authorization, and error checks passed.");
