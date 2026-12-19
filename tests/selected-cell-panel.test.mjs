import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

class HTMLElement {
    constructor() {
        this.children = [];
        this.dataset = {};
        this.textContent = "";
    }

    replaceChildren(...children) {
        this.children = children;
        this.textContent = "";
    }

    append(...children) {
        this.children.push(...children);
    }
}

class HTMLOutputElement extends HTMLElement {}

const root = new URL("../", import.meta.url);
const context = vm.createContext({
    HTMLElement,
    HTMLOutputElement,
    document: {
        createElement(tagName) {
            const element = new HTMLElement();
            element.tagName = tagName;
            return element;
        },
        createTextNode(text) {
            return { textContent: text };
        }
    }
});
const source = await readFile(
    new URL("static/selected-cell-panel.js", root),
    "utf8"
);
const module = new vm.SourceTextModule(source, { context });
await module.link(() => {
    throw new Error("selected-cell-panel.js must not import modules");
});
await module.evaluate();

function createPanel(canViewCharacter) {
    const outputs = new Map([
        ["#selected-cell-x", new HTMLOutputElement()],
        ["#selected-cell-y", new HTMLOutputElement()],
        ["#selected-cell-terrain", new HTMLOutputElement()],
        ["#selected-cell-cost", new HTMLOutputElement()],
        ["#selected-cell-variant", new HTMLOutputElement()],
        ["#selected-cell-occupant", new HTMLElement()]
    ]);
    const panel = new HTMLElement();
    panel.dataset.canViewCharacter = String(canViewCharacter);
    panel.querySelector = (selector) => outputs.get(selector) ?? null;
    return { panel, outputs };
}

const adminPanel = createPanel(true);
const updateAdminPanel = module.namespace.createSelectedCellPanel(
    adminPanel.panel
);
updateAdminPanel(null, null);
assert.equal(adminPanel.panel.dataset.selected, "false");
updateAdminPanel(
    { x: 37, y: 17 },
    {
        terrainName: "Plaine",
        entryCostLabel: "1 PM",
        variant: 3,
        occupant: { id: 8, nom: "Ba", matricule: "121" }
    }
);
assert.equal(adminPanel.panel.dataset.selected, "true");
const adminOccupant = adminPanel.outputs.get("#selected-cell-occupant");
assert.equal(adminOccupant.children[0].tagName, "a");
assert.equal(adminOccupant.children[0].href, "/admin/personnages/8");
assert.equal(adminOccupant.children.length, 1);
assert.equal(adminOccupant.children[0].textContent, "Ba [121]");

updateAdminPanel({ x: 0, y: 0 }, { occupant: null });
assert.equal(adminOccupant.textContent, "Aucune");

const playerPanel = createPanel(false);
const updatePlayerPanel = module.namespace.createSelectedCellPanel(
    playerPanel.panel
);
updatePlayerPanel(
    { x: 37, y: 17 },
    { occupant: { id: 8, nom: "Ba", matricule: "121" } }
);
const playerOccupant = playerPanel.outputs.get("#selected-cell-occupant");
assert.equal(
    playerOccupant.children.some((child) => child.tagName === "a"),
    false
);
assert.equal(playerOccupant.children.length, 1);
assert.equal(playerOccupant.children[0].textContent, "Ba [121]");

console.log("Selected-cell occupant display and permission-aware link checks passed.");
