import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

class Element {
    constructor() {
        this.children = [];
        this.dataset = {};
        this.style = {};
        this.listeners = new Map();
        this.textContent = "";
        this.value = "";
        this.hidden = false;
        this.disabled = false;
    }

    addEventListener(type, listener) {
        const listeners = this.listeners.get(type) ?? [];
        listeners.push(listener);
        this.listeners.set(type, listeners);
    }

    async emit(type, event = {}) {
        for (const listener of this.listeners.get(type) ?? []) {
            await listener({ target: this, ...event });
        }
    }

    append(...elements) {
        this.children.push(...elements);
    }

    replaceChildren(...elements) {
        this.children = elements;
    }

    querySelectorAll(selector) {
        if (selector === "[data-variant]") {
            return this.children.filter((child) => child.dataset.variant);
        }
        return this.children;
    }

    setAttribute(name, value) {
        this.attributes ??= {};
        this.attributes[name] = value;
    }
}

class HTMLCanvasElement extends Element {}
class HTMLButtonElement extends Element {}
class HTMLInputElement extends Element {
    get valueAsNumber() {
        return this.value === "" ? Number.NaN : Number(this.value);
    }
}
class HTMLSelectElement extends Element {
    constructor(options, value) {
        super();
        this.options = options;
        this.value = value;
        this.selectedOptions = [];
    }

    get selectedOptions() {
        return this.options.filter((option) => option.value === this.value);
    }

    set selectedOptions(value) {
        this._selectedOptions = value;
    }
}

class HTMLElement extends Element {}

const mapData = {
    terres_neutres: createMap("terres_neutres", "Terres Neutres", 4, 3, "plain"),
    enfer: createMap("enfer", "Enfer", 3, 2, "forest"),
    paradis: createMap("paradis", "Paradis", 3, 2, "plain"),
    limbes: createMap("limbes", "Limbes", 3, 2, "plain")
};

function createMap(code, name, largeur, hauteur, terrainCode) {
    const cases = [];
    for (let x = 0; x < largeur; x += 1) {
        for (let y = 0; y < hauteur; y += 1) {
            cases.push({ x, y, terrain_code: terrainCode, variant: 1 });
        }
    }
    return { code, nom: name, largeur, hauteur, cases };
}

function createRuntime(page) {
    const elements = new Map();
    const modeButtons = [
        new HTMLButtonElement(),
        new HTMLButtonElement()
    ];
    modeButtons[0].dataset.mapMode = "selection";
    modeButtons[1].dataset.mapMode = "edition";
    const mapOptions = Object.values(mapData).map((map) => ({
        value: map.code,
        textContent: map.nom
    }));

    function addElement(id, Type = HTMLElement) {
        const element = new Type();
        elements.set(id, element);
        return element;
    }

    const canvas = addElement(
        page === "admin" ? "admin-map-grid" : "route-grid",
        HTMLCanvasElement
    );
    const mapSelector = addElement(
        page === "admin" ? "admin-map-selector" : "route-map-selector",
        class extends HTMLSelectElement {
            constructor() {
                super(mapOptions, "terres_neutres");
            }
        }
    );
    const overlays = new HTMLElement();
    const selectedCellPanel = new HTMLElement();
    const gridCalls = [];
    const routeCalls = [];
    const markerCalls = [];
    const roadOrientations = [];
    const fetchCalls = [];
    const selectedCellUpdates = [];
    const drawEvents = [];
    const globals = {
        gridCalls,
        routeCalls,
        markerCalls,
        roadOrientations,
        fetchCalls,
        selectedCellUpdates,
        drawEvents,
        HTMLCanvasElement,
        HTMLButtonElement,
        HTMLInputElement,
        HTMLSelectElement,
        HTMLElement,
        document: {
            getElementById(id) {
                return elements.get(id) ?? null;
            },
            querySelector(selector) {
                return selector === ".canvas-overlays"
                    ? overlays
                    : selectedCellPanel;
            },
            querySelectorAll() {
                return modeButtons;
            },
            createElement() {
                return new HTMLElement();
            }
        },
        window: { addEventListener() {} },
        fetch: async (url) => {
            fetchCalls.push(url);
            if (url.includes("/personnages")) {
                const code = url.split("/")[3];
                return {
                    ok: true,
                    status: 200,
                    json: async () => ({
                        personnages: code === "terres_neutres"
                            ? [{
                                id: 7,
                                nom: "Ba",
                                matricule: "121",
                                x: 1,
                                y: 1,
                                image_url: "/static/images/LogoMR03.png",
                                famille: null
                            }]
                            : []
                    })
                };
            }
            const code = decodeURIComponent(url.slice(url.lastIndexOf("/") + 1));
            const data = mapData[code];
            return {
                ok: Boolean(data),
                status: data ? 200 : 404,
                json: async () => data
            };
        }
    };

    if (page === "admin") {
        addElement("admin-map-show-coordinates", HTMLInputElement).checked = false;
        addElement("admin-map-name");
        addElement("terrain-tools");
        addElement("terrain-picker");
        addElement("variant-tools");
        addElement("variant-heading");
        addElement("variant-picker");
        const saveButton = addElement("admin-map-save", HTMLButtonElement);
        saveButton.textContent = "Enregistrer";
        addElement("admin-map-save-status");
    } else {
        addElement("show-coordinates", HTMLInputElement).checked = false;
        addElement("route-map-load-status");
        addElement("route-planner-controls");
        addElement("route-point-picker");
        addElement("route-planner-heading");
        addElement("route-point-guidance");
        addElement("route-coordinate-x", HTMLInputElement);
        addElement("route-coordinate-y", HTMLInputElement);
        addElement("route-point-confirm", HTMLButtonElement);
        addElement("route-return-to-start", HTMLButtonElement);
        addElement("route-summary");
        addElement("route-start-summary");
        addElement("route-end-summary");
        addElement("route-result-cost");
        addElement("route-total-cost");
        addElement("route-result-message");
        addElement("route-planner-status");
        addElement("route-edit-start", HTMLButtonElement);
        addElement("route-edit-end", HTMLButtonElement);
        addElement("route-reset", HTMLButtonElement);
    }

    return {
        context: vm.createContext(globals),
        elements,
        mapSelector,
        gridCalls,
        routeCalls,
        markerCalls,
        roadOrientations,
        fetchCalls,
        selectedCellUpdates,
        drawEvents
    };
}

function moduleSource(specifier, runtime) {
    if (specifier === "./hex-grid.js") {
        return `
            export const HEX_GRID_ORIENTATION = { FLAT: "flat", POINTY: "pointy" };
            export function getMapOrientation(code) {
                return code === "terres_neutres" ? "flat" : "pointy";
            }
            let currentStrokeStyle;
            const drawContext = {
                set strokeStyle(value) { currentStrokeStyle = value; },
                save() {}, restore() {}, beginPath() {}, closePath() {},
                moveTo() {}, lineTo() {},
                stroke() { globalThis.drawEvents.push(currentStrokeStyle); },
                fill() {},
                quadraticCurveTo() {},
                fillText(label) { globalThis.drawEvents.push("flag:" + label); },
                strokeText() {}
            };
            export function createHexGrid(canvas, options) {
                globalThis.gridCalls.push(options);
                options.onMapOverlay?.(drawContext, {
                    hexRadius: options.hexRadius ?? 42,
                    orientation: options.orientation
                });
                return {
                    dispose() {},
                    redraw() {
                        options.onMapOverlay?.(drawContext, {
                            hexRadius: options.hexRadius ?? 42,
                            orientation: options.orientation
                        });
                    },
                    setCoordinatesVisible() {},
                    setSelectedCell() {},
                    getSelectedCell() { return null; }
                };
            }
            export function drawDesertTexture() {}
            export function drawForestTrees() {}
            export function getHexCellCenter(point, radius, orientation) {
                globalThis.markerCalls.push({ point, orientation });
                return point;
            }
            export function drawMountain() {}
            export function drawRoadNetwork(context, cells, radius, orientation) {
                globalThis.roadOrientations.push(orientation);
            }
            export function drawPlainMarks() {}
            export function drawSnowTexture() {}
            export function traceHexagonPath() {}
        `;
    }
    if (specifier === "./selected-cell-panel.js") {
        return `
            export function createSelectedCellPanel() {
                return (cell, details) => {
                    globalThis.selectedCellUpdates.push({ cell, details });
                };
            }
        `;
    }
    if (specifier === "./terrain-catalog.js") {
        return `
            export const TERRAIN_CATALOG = [
                { code: "plain", name: "Plaine", entryCost: 1, color: "#123456" },
                { code: "forest", name: "Forêt", entryCost: 2, color: "#456789" }
            ];
            export function getTerrainByCode(code) {
                return TERRAIN_CATALOG.find((terrain) => terrain.code === code);
            }
            export function getTerrainVariants(code) {
                return [{ number: 1, color: getTerrainByCode(code).color }];
            }
        `;
    }
    if (specifier === "./character-layer.js") {
        return `
            export function createCharacterLayer() {
                return {
                    setRedraw() {},
                    setPersonnages() {},
                    clear() {},
                    getPersonnages() { return []; },
                    draw() { globalThis.drawEvents.push("characters"); }
                };
            }
        `;
    }
    if (specifier === "./route-finder.js") {
        return `
            export function findOptimalRoute(start, end, cells, orientation) {
                globalThis.routeCalls.push({
                    start,
                    end,
                    cells: Array.from(cells.entries()),
                    orientation
                });
                const pathCells = start.x === 0
                    ? [start, { x: 1, y: 0 }, { x: 1, y: 1 }, end]
                    : [start, end];
                return { cells: pathCells, totalCost: 1 };
            }
        `;
    }
    throw new Error(`Unexpected module import: ${specifier}`);
}

async function loadPageModule(filename, runtime) {
    const source = await readFile(new URL(`../static/${filename}`, import.meta.url), "utf8");
    const module = new vm.SourceTextModule(source, {
        context: runtime.context,
        identifier: filename
    });
    await module.link(async (specifier) => (
        new vm.SourceTextModule(moduleSource(specifier, runtime), {
            context: runtime.context,
            identifier: `${filename}:${specifier}`
        })
    ));
    await module.evaluate();
    await new Promise((resolve) => setImmediate(resolve));
}

async function test(name, run) {
    try {
        await run();
        console.log(`PASS ${name}`);
    } catch (error) {
        console.error(`FAIL ${name}`);
        console.error(error);
        process.exitCode = 1;
    }
}

await test("route planner switches maps, dimensions, orientation, and route data", async () => {
    const runtime = createRuntime("route");
    await loadPageModule("route-grid.js", runtime);

    assert.deepEqual(runtime.fetchCalls, [
        "/api/admin/cartes/terres_neutres",
        "/api/cartes/terres_neutres/personnages"
    ]);
    assert.equal(runtime.gridCalls[0].orientation, "flat");
    assert.equal(runtime.gridCalls[0].columns, 4);
    assert.equal(runtime.gridCalls[0].rows, 3);

    const getInput = (id) => runtime.elements.get(id);
    const initialGrid = runtime.gridCalls[0];
    initialGrid.onSelectionChange({ x: 1, y: 1 });
    assert.deepEqual(
        runtime.selectedCellUpdates.at(-1).details.occupant,
        { id: 7, nom: "Ba", matricule: "121", x: 1, y: 1,
            image_url: "/static/images/LogoMR03.png", famille: null }
    );
    initialGrid.onSelectionChange({ x: 0, y: 0 });
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant, null);
    initialGrid.interactionMode.onCellClick(
        { x: 1, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    await getInput("route-point-confirm").emit("click");
    initialGrid.interactionMode.onCellClick(
        { x: 3, y: 2 },
        {},
        { setSelectedCell() {} }
    );
    await getInput("route-point-confirm").emit("click");
    assert.equal(
        getInput("route-result-message").textContent,
        "1 case traversée."
    );
    assert.equal(getInput("route-total-cost").textContent, "1 PM");
    const drawEvents = runtime.drawEvents;
    const routeOutlineIndex = drawEvents.lastIndexOf("#11161e");
    const routeStrokeIndex = drawEvents.lastIndexOf("#41d66f");
    const characterLayerIndex = drawEvents.lastIndexOf("characters");
    const destinationFlagIndex = drawEvents.lastIndexOf("flag:A");
    assert.ok(routeOutlineIndex >= 0);
    assert.ok(routeStrokeIndex >= 0);
    assert.ok(routeOutlineIndex < routeStrokeIndex);
    assert.ok(routeStrokeIndex < characterLayerIndex);
    assert.ok(characterLayerIndex < destinationFlagIndex);
    assert.equal(runtime.routeCalls[0].orientation, "flat");
    assert.equal(runtime.routeCalls[0].cells.length, 12);
    assert.ok(runtime.routeCalls[0].cells.every(
        ([, cell]) => cell.terrainCode === "plain"
    ));
    assert.ok(runtime.markerCalls.length > 0);
    assert.ok(runtime.markerCalls.every(
        (marker) => marker.orientation === "flat"
    ));

    runtime.mapSelector.value = "enfer";
    await runtime.mapSelector.emit("change");
    await new Promise((resolve) => setImmediate(resolve));
    const markerCountBeforeSwitchRoute = runtime.markerCalls.length;
    const activeGrid = runtime.gridCalls[1];
    assert.equal(runtime.fetchCalls[2], "/api/admin/cartes/enfer");
    assert.equal(activeGrid.orientation, "pointy");
    assert.equal(activeGrid.columns, 3);
    assert.equal(activeGrid.rows, 2);
    assert.equal(getInput("route-coordinate-x").max, "2");
    assert.equal(getInput("route-coordinate-y").max, "1");
    activeGrid.onSelectionChange({ x: 1, y: 1 });
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant, null);

    activeGrid.interactionMode.onCellClick(
        { x: 0, y: 0 },
        {},
        { setSelectedCell() {} }
    );
    await getInput("route-point-confirm").emit("click");
    activeGrid.interactionMode.onCellClick(
        { x: 2, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    await getInput("route-point-confirm").emit("click");
    assert.equal(
        getInput("route-result-message").textContent,
        "3 cases traversées."
    );
    const selectedRoute = runtime.routeCalls[1];
    assert.equal(selectedRoute.orientation, "pointy");
    assert.equal(selectedRoute.cells.length, 6);
    assert.ok(selectedRoute.cells.every(
        ([, cell]) => cell.terrainCode === "forest"
    ));
    const activeMapMarkers = runtime.markerCalls.slice(markerCountBeforeSwitchRoute);
    assert.ok(activeMapMarkers.length > 0);
    assert.ok(activeMapMarkers.every(
        (marker) => marker.orientation === "pointy"
    ));
    assert.ok(activeMapMarkers.some(
        (marker) => marker.point.x === 0 && marker.point.y === 0
    ));
    assert.ok(activeMapMarkers.some(
        (marker) => marker.point.x === 2 && marker.point.y === 1
    ));
});

await test("admin map editor switches to the selected map orientation", async () => {
    const runtime = createRuntime("admin");
    await loadPageModule("admin-map.js", runtime);

    assert.deepEqual(runtime.fetchCalls, [
        "/api/admin/cartes/terres_neutres",
        "/api/cartes/terres_neutres/personnages"
    ]);
    assert.equal(runtime.gridCalls[0].orientation, "flat");
    assert.equal(runtime.gridCalls[0].columns, 4);
    assert.equal(runtime.gridCalls[0].rows, 3);
    runtime.gridCalls[0].onSelectionChange({ x: 1, y: 1 });
    assert.deepEqual(
        runtime.selectedCellUpdates.at(-1).details.occupant,
        { id: 7, nom: "Ba", matricule: "121", x: 1, y: 1,
            image_url: "/static/images/LogoMR03.png", famille: null }
    );
    runtime.gridCalls[0].onSelectionChange({ x: 0, y: 0 });
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant, null);

    runtime.mapSelector.value = "enfer";
    await runtime.mapSelector.emit("change");
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(runtime.fetchCalls[2], "/api/admin/cartes/enfer");
    assert.equal(runtime.gridCalls[1].orientation, "pointy");
    assert.equal(runtime.gridCalls[1].columns, 3);
    assert.equal(runtime.gridCalls[1].rows, 2);
    runtime.gridCalls[1].onSelectionChange({ x: 1, y: 1 });
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant, null);
    assert.equal(runtime.elements.get("admin-map-name").textContent, "Enfer");
    assert.deepEqual(runtime.roadOrientations, ["flat", "pointy"]);
});

console.log("Map selection integration checks completed.");
