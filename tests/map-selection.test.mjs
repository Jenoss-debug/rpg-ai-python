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
        if (selector === "input[type='checkbox']:checked") {
            const descendants = [];
            const visit = (element) => {
                if (element.type === "checkbox") {
                    descendants.push(element);
                }
                for (const child of element.children ?? []) {
                    visit(child);
                }
            };
            visit(this);
            return descendants.filter((element) => element.checked);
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
class HTMLTextAreaElement extends Element {}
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
    addElement("character-movement-panel");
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
    const routePlanner = new HTMLElement();
    elements.set("route-planner", routePlanner);
    const gridCalls = [];
    const routeCalls = [];
    const markerCalls = [];
    const roadOrientations = [];
    const fetchCalls = [];
    const selectedCellUpdates = [];
    const drawEvents = [];
    const movementControllers = [];
    const destinationClicks = [];
    const characterSets = [];
    const globals = {
        gridCalls,
        routeCalls,
        markerCalls,
        roadOrientations,
        fetchCalls,
        selectedCellUpdates,
        drawEvents,
        movementControllers,
        destinationClicks,
        characterSets,
        HTMLCanvasElement,
        HTMLButtonElement,
        HTMLInputElement,
        HTMLTextAreaElement,
        HTMLSelectElement,
        HTMLElement,
        document: {
            getElementById(id) {
                return elements.get(id) ?? null;
            },
            querySelector(selector) {
                if (selector === ".canvas-overlays") {
                    return overlays;
                }
                if (selector === ".route-planner") {
                    return routePlanner;
                }
                return selectedCellPanel;
            },
            querySelectorAll() {
                return modeButtons;
            },
            createElement() {
                return new HTMLElement();
            },
            createTextNode(text) {
                const node = new HTMLElement();
                node.textContent = text;
                return node;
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
        addElement("route-intermediate-summary");
        addElement("route-result-cost");
        addElement("route-total-cost");
        addElement("route-result-message");
        addElement("route-planner-status");
        addElement("route-edit-start", HTMLButtonElement);
        addElement("route-edit-end", HTMLButtonElement);
        addElement("route-reset", HTMLButtonElement);
        addElement("route-save", HTMLButtonElement);
        addElement("route-add-intermediate", HTMLButtonElement);
        addElement("route-name", HTMLInputElement);
        addElement("route-step-commandes");
        addElement("route-step-commandes-heading");
        addElement("route-step-commandes-status");
        addElement("route-step-commandes-list");
        addElement("route-step-comment", HTMLTextAreaElement);
        addElement("route-cancel-point", HTMLButtonElement);
        addElement("route-remove-selected-step", HTMLButtonElement);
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
        drawEvents,
        movementControllers,
        destinationClicks,
        characterSets,
        modeButtons
    };
}

function moduleSource(specifier, runtime) {
    if (specifier.startsWith("./hex-grid.js")) {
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
                let selectedCell = null;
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
                    setSelectedCell(cell) {
                        selectedCell = cell;
                        options.onSelectionChange?.(cell);
                    },
                    getSelectedCell() { return selectedCell; }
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
    if (specifier === "./character-movement.js") {
        return `
            export function createCharacterMovement(panel, options) {
                const controller = {
                    enabled: true,
                    selecting: false,
                    selectedCharacter: null,
                    setSelectedCharacter(character) {
                        this.selectedCharacter = character ?? null;
                    },
                    isSaving() {
                        return this.saving ?? false;
                    },
                    setEnabled(enabled) {
                        this.enabled = enabled;
                        if (!enabled) this.selecting = false;
                    },
                    handleDestinationClick(cell) {
                        globalThis.destinationClicks.push(cell);
                        return this.enabled && this.selecting;
                    },
                    onCharacterMoved: options.onCharacterMoved
                };
                globalThis.movementControllers.push(controller);
                return controller;
            }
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
                let personnages = [];
                return {
                    setRedraw() {},
                    setPersonnages(next) {
                        personnages = next;
                        globalThis.characterSets.push(next);
                    },
                    clear() {},
                    getPersonnages() { return personnages; },
                    draw() { globalThis.drawEvents.push("characters"); }
                };
            }
        `;
    }
    if (specifier.startsWith("./route-finder.js")) {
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
            export function findOptimalRouteThroughPoints(
                points, cells, orientation
            ) {
                const segments = [];
                let totalCost = 0;
                for (let index = 0; index < points.length - 1; index += 1) {
                    const segment = findOptimalRoute(
                        points[index],
                        points[index + 1],
                        cells,
                        orientation
                    );
                    segments.push(segment);
                    totalCost += segment.totalCost;
                }
                return {
                    cells: [points[0]].concat(
                        segments.flatMap((segment) => segment.cells.slice(1))
                    ),
                    totalCost
                };
            }
        `;
    }
    if (specifier === "./route-persistence.js") {
        return `
            export async function saveRouteRecord(options) {
                return globalThis.routePersistence(options);
            }
        `;
    }
    if (specifier.startsWith("./route-step-markers.js")) {
        return `
            export function drawRoutePath(context, points, radius) {
                if (points.length > 1) {
                    globalThis.drawEvents.push("#11161e", "#41d66f");
                }
            }
            export function drawRouteStepDiamonds(context, steps) {
                if (steps.length) globalThis.drawEvents.push("step-diamonds");
            }
            export function drawRouteStepNumbers(context, steps) {
                if (steps.length) globalThis.drawEvents.push("step-numbers");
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
    const movementController = runtime.movementControllers[0];
    let normalSelectionCalls = 0;
    movementController.selecting = true;
    initialGrid.interactionMode.onCellClick(
        { x: 2, y: 1 },
        {},
        { setSelectedCell() { normalSelectionCalls += 1; } }
    );
    assert.equal(normalSelectionCalls, 0);
    assert.deepEqual(runtime.destinationClicks.at(-1), { x: 2, y: 1 });
    movementController.selecting = false;
    initialGrid.interactionMode.onCellClick(
        { x: 0, y: 0 },
        {},
        { setSelectedCell() { normalSelectionCalls += 1; } }
    );
    assert.equal(normalSelectionCalls, 1);
    initialGrid.onSelectionChange({ x: 1, y: 1 });
    assert.deepEqual(
        runtime.selectedCellUpdates.at(-1).details.occupant,
        { id: 7, nom: "Ba", matricule: "121", x: 1, y: 1,
            image_url: "/static/images/LogoMR03.png", famille: null }
    );
    const previousCharacter = {
        id: 7,
        nom: "Ba",
        matricule: "121",
        x: 1,
        y: 1
    };
    const movedCharacter = {
        ...previousCharacter,
        x: 2,
        y: 1,
        plan: "terres_neutres"
    };
    movementController.onCharacterMoved(movedCharacter, previousCharacter);
    const updatedTokens = runtime.characterSets.at(-1);
    assert.equal(updatedTokens.length, 1);
    assert.equal(updatedTokens[0].id, 7);
    assert.equal(updatedTokens[0].x, 2);
    assert.equal(updatedTokens[0].y, 1);
    assert.equal(runtime.selectedCellUpdates.at(-1).cell.x, 2);
    assert.equal(runtime.selectedCellUpdates.at(-1).cell.y, 1);
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant.x, 2);
    const characterOnAnotherPlan = {
        ...movedCharacter,
        x: 1,
        y: 1,
        plan: "enfer"
    };
    movementController.onCharacterMoved(characterOnAnotherPlan, movedCharacter);
    assert.equal(runtime.characterSets.at(-1).length, 0);
    assert.equal(movementController.selectedCharacter, null);
    assert.equal(runtime.selectedCellUpdates.at(-1).details, null);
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
    assert.equal(getInput("route-step-commandes").hidden, false);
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

    for (const code of ["paradis", "limbes", "terres_neutres"]) {
        runtime.mapSelector.value = code;
        await runtime.mapSelector.emit("change");
        await new Promise((resolve) => setImmediate(resolve));
        assert.ok(runtime.fetchCalls.includes(`/api/admin/cartes/${code}`));
        assert.equal(
            runtime.gridCalls.at(-1).orientation,
            code === "terres_neutres" ? "flat" : "pointy"
        );
    }
});

await test("reopens a multi-step route, adds a step, and saves it as an update", async () => {
    const runtime = createRuntime("route");
    const planner = runtime.elements.get("route-planner");
    planner.dataset.trajetId = "13";
    const saveCalls = [];
    let failSave = false;
    runtime.context.URL = URL;
    runtime.context.window.location = {
        href: "http://localhost/preparation-itineraires?trajet_id=13"
    };
    runtime.context.window.history = { replaceState() {} };
    runtime.context.fetch = async (url, options) => {
        runtime.fetchCalls.push(url);
        if (url === "/api/admin/cartes/terres_neutres") {
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    ...mapData.terres_neutres,
                    id: 4
                })
            };
        }
        if (url === "/api/cartes/terres_neutres/personnages") {
            return {
                ok: true,
                status: 200,
                json: async () => ({ personnages: [] })
            };
        }
        if (url === "/api/trajets/13") {
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    id: 13,
                    nom: "Route de test",
                    mission_id: 7,
                    etapes: [
                        { id: 31, position: 0, carte_code: "terres_neutres", x: 0, y: 0, commentaire: "Départ actuel", commandes: [] },
                        { id: 32, position: 1, carte_code: "terres_neutres", x: 1, y: 0, commentaire: "Commentaire du détour", commandes: [{ id: 21, reference: "C-21" }] },
                        { id: 33, position: 2, carte_code: "terres_neutres", x: 2, y: 1, commentaire: "Arrivée actuelle", commandes: [] }
                    ],
                    destinations: [
                        { id: 21, reference: "C-21", carte_id: 4, x: 2, y: 1 },
                        { id: 22, reference: "C-22", carte_id: 4, x: 2, y: 1 }
                    ],
                    commandes_mission: [
                        { id: 21, reference: "C-21", intitule: "Commande 21" },
                        { id: 22, reference: "C-22", intitule: "Commande 22" }
                    ]
                })
            };
        }
        throw new Error(`Unexpected fetch URL: ${url}`);
    };
    runtime.context.window.fetch = runtime.context.fetch;
    runtime.context.routePersistence = async (options) => {
        saveCalls.push(options);
        if (failSave) {
            throw new Error("Connexion interrompue.");
        }
        return {
            saved: { id: options.existingId },
            orderedSteps: options.payload.etapes.map((step, position) => ({
                id: step.id ?? 44,
                position
            }))
        };
    };

    await loadPageModule("route-grid.js", runtime);
    await new Promise((resolve) => setImmediate(resolve));

    assert.equal(runtime.routeCalls.length, 2);
    assert.equal(runtime.elements.get("route-name").value, "Route de test");
    assert.ok(runtime.markerCalls.some(
        ({ point }) => point.x === 2 && point.y === 1
    ));
    const stepDiamondIndex = runtime.drawEvents.lastIndexOf("step-diamonds");
    const characterLayerIndex = runtime.drawEvents.lastIndexOf("characters");
    const endpointFlagIndex = runtime.drawEvents.lastIndexOf("flag:A");
    const stepNumberIndex = runtime.drawEvents.lastIndexOf("step-numbers");
    assert.ok(stepDiamondIndex >= 0);
    assert.ok(stepDiamondIndex < characterLayerIndex);
    assert.ok(characterLayerIndex < endpointFlagIndex);
    assert.ok(endpointFlagIndex < stepNumberIndex);

    const grid = runtime.gridCalls[0];
    grid.interactionMode.onCellClick(
        { x: 0, y: 0 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(
        runtime.elements.get("route-remove-selected-step").hidden,
        true
    );
    await runtime.elements.get("route-remove-selected-step").emit("click");
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Départ"
    );
    const stepComment = runtime.elements.get("route-step-comment");
    assert.equal(stepComment.value, "Départ actuel");
    grid.interactionMode.onCellClick(
        { x: 2, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(stepComment.value, "Arrivée actuelle");
    assert.equal(
        runtime.elements.get("route-remove-selected-step").hidden,
        true
    );
    await runtime.elements.get("route-remove-selected-step").emit("click");
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Arrivée"
    );
    grid.interactionMode.onCellClick(
        { x: 1, y: 0 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(stepComment.value, "Commentaire du détour");
    stepComment.value = "Détour nécessaire";
    await stepComment.emit("input");
    assert.equal(
        runtime.elements.get("route-remove-selected-step").hidden,
        false
    );
    const commandLabels = runtime.elements.get("route-step-commandes-list").children;
    assert.equal(commandLabels.length, 2);
    assert.equal(commandLabels[0].children[0].checked, true);
    assert.equal(commandLabels[1].children[0].checked, false);
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Étape 1"
    );
    commandLabels[1].children[0].checked = true;
    await commandLabels[1].children[0].emit("change");

    await runtime.elements.get("route-add-intermediate").emit("click");
    assert.match(
        runtime.elements.get("route-point-guidance").textContent,
        /ajouter immédiatement/
    );
    assert.equal(runtime.elements.get("route-return-to-start").hidden, true);
    grid.interactionMode.onCellClick(
        { x: 3, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(runtime.elements.get("route-point-picker").hidden, true);
    assert.equal(runtime.elements.get("route-summary").hidden, false);
    assert.equal(
        runtime.elements.get("route-remove-selected-step").hidden,
        false
    );
    const intermediateCount = (
        runtime.elements.get("route-intermediate-summary").textContent.match(/\(/g) || []
    ).length;
    await runtime.elements.get("route-point-confirm").emit("click");
    assert.match(
        runtime.elements.get("route-intermediate-summary").textContent,
        /\(3, 1\)/
    );
    assert.equal(
        runtime.elements.get("route-intermediate-summary").textContent.match(/\(/g).length,
        intermediateCount
    );

    await runtime.elements.get("route-save").emit("click");
    assert.equal(saveCalls.length, 1);
    assert.equal(saveCalls[0].existingId, 13);
    assert.deepEqual(
        Array.from(saveCalls[0].payload.etapes, (step) => step.id),
        [31, 32, null, 33]
    );
    assert.deepEqual(
        Array.from(saveCalls[0].payload.etapes, (step) => step.commentaire),
        ["Départ actuel", "Détour nécessaire", "", "Arrivée actuelle"]
    );
    assert.deepEqual(
        Array.from(saveCalls[0].payload.etapes[1].commandes),
        [21, 22]
    );
    assert.equal(
        runtime.elements.get("route-planner-status").textContent,
        "Route de test enregistré."
    );
    assert.equal(
        runtime.elements.get("route-planner-status").dataset.emphasized,
        "true"
    );
    failSave = true;
    await runtime.elements.get("route-save").emit("click");
    assert.match(
        runtime.elements.get("route-planner-status").textContent,
        /Connexion interrompue/
    );
});

await test("manual coordinates still add an intermediate step on confirmation", async () => {
    const runtime = createRuntime("route");
    const saveCalls = [];
    runtime.context.URL = URL;
    runtime.context.window.location = {
        href: "http://localhost/preparation-itineraires"
    };
    runtime.context.window.history = { replaceState() {} };
    runtime.context.window.fetch = runtime.context.fetch;
    runtime.context.routePersistence = async (options) => {
        saveCalls.push(options);
        return {
            saved: { id: 45 },
            orderedSteps: options.payload.etapes.map((step, position) => ({
                id: position + 60,
                position
            }))
        };
    };
    await loadPageModule("route-grid.js", runtime);
    await new Promise((resolve) => setImmediate(resolve));

    const x = runtime.elements.get("route-coordinate-x");
    const y = runtime.elements.get("route-coordinate-y");
    const confirm = runtime.elements.get("route-point-confirm");
    const comment = runtime.elements.get("route-step-comment");
    x.value = "0";
    y.value = "0";
    await confirm.emit("click");
    assert.equal(runtime.elements.get("route-step-commandes").hidden, false);
    comment.value = "Départ sécurisé";
    await comment.emit("input");
    x.value = "3";
    y.value = "2";
    await confirm.emit("click");
    assert.equal(runtime.elements.get("route-summary").hidden, false);
    comment.value = "Arrivée confirmée";
    await comment.emit("input");

    await runtime.elements.get("route-add-intermediate").emit("click");
    x.value = "2";
    y.value = "1";
    await confirm.emit("click");
    assert.match(
        runtime.elements.get("route-intermediate-summary").textContent,
        /\(2, 1\)/
    );
    assert.equal(runtime.elements.get("route-point-picker").hidden, true);
    assert.equal(runtime.elements.get("route-remove-selected-step").hidden, false);
    comment.value = "Commentaire à supprimer avec l’étape";
    await comment.emit("input");
    await runtime.elements.get("route-remove-selected-step").emit("click");

    await runtime.elements.get("route-add-intermediate").emit("click");
    x.value = "1";
    y.value = "1";
    await confirm.emit("click");
    comment.value = "Détour choisi";
    await comment.emit("input");
    await runtime.elements.get("route-save").emit("click");

    assert.deepEqual(
        Array.from(saveCalls[0].payload.etapes, (step) => step.commentaire),
        ["Départ sécurisé", "Détour choisi", "Arrivée confirmée"]
    );
    assert.equal(comment.value, "Détour choisi");
    const grid = runtime.gridCalls[0];
    grid.interactionMode.onCellClick(
        { x: 0, y: 0 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(comment.value, "Départ sécurisé");
    grid.interactionMode.onCellClick(
        { x: 3, y: 2 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(comment.value, "Arrivée confirmée");
});

await test("new routes created from a mission keep the mission context", async () => {
    const runtime = createRuntime("route");
    runtime.elements.get("route-planner").dataset.missionId = "7";
    const missionCommandsElement = new HTMLElement();
    missionCommandsElement.textContent = JSON.stringify([
        { id: 21, reference: "MR-21", intitule: "Livraison pour Ba" },
        { id: 22, reference: "MR-22", intitule: "Livraison pour Martin" }
    ]);
    runtime.elements.set("route-mission-commandes", missionCommandsElement);
    const saveCalls = [];
    runtime.context.URL = URL;
    runtime.context.window.location = {
        href: "http://localhost/preparation-itineraires?mission_id=7"
    };
    runtime.context.window.history = { replaceState() {} };
    runtime.context.window.fetch = runtime.context.fetch;
    runtime.context.routePersistence = async (options) => {
        saveCalls.push(options);
        return {
            saved: { id: 14 },
            orderedSteps: options.payload.etapes.map((step, position) => ({
                id: position + 40,
                position
            }))
        };
    };

    await loadPageModule("route-grid.js", runtime);
    await new Promise((resolve) => setImmediate(resolve));
    const grid = runtime.gridCalls[0];
    grid.interactionMode.onCellClick(
        { x: 0, y: 0 },
        {},
        { setSelectedCell() {} }
    );
    await runtime.elements.get("route-point-confirm").emit("click");
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Départ"
    );
    let commandLabels = runtime.elements.get("route-step-commandes-list").children;
    assert.equal(commandLabels.length, 2);
    assert.equal(commandLabels[0].children[0].checked, true);
    assert.equal(commandLabels[0].className, "route-step-command");
    assert.equal(commandLabels[0].children.length, 2);
    assert.equal(
        commandLabels[0].children[1].children[0].textContent,
        "MR-21"
    );
    assert.equal(
        commandLabels[0].children[1].children[1].textContent,
        "Livraison pour Ba"
    );
    commandLabels[0].children[0].checked = false;
    await commandLabels[0].children[0].emit("change");

    grid.interactionMode.onCellClick(
        { x: 3, y: 2 },
        {},
        { setSelectedCell() {} }
    );
    await runtime.elements.get("route-point-confirm").emit("click");
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Arrivée"
    );

    await runtime.elements.get("route-add-intermediate").emit("click");
    grid.interactionMode.onCellClick(
        { x: 2, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    await runtime.elements.get("route-point-confirm").emit("click");
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Étape 1"
    );
    commandLabels = runtime.elements.get("route-step-commandes-list").children;
    assert.equal(commandLabels[0].children[0].checked, true);
    commandLabels[1].children[0].checked = false;
    await commandLabels[1].children[0].emit("change");

    await runtime.elements.get("route-add-intermediate").emit("click");
    grid.interactionMode.onCellClick(
        { x: 3, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    await runtime.elements.get("route-point-confirm").emit("click");
    await runtime.elements.get("route-remove-selected-step").emit("click");
    assert.equal(runtime.elements.get("route-step-commandes").hidden, true);
    grid.interactionMode.onCellClick(
        { x: 2, y: 1 },
        {},
        { setSelectedCell() {} }
    );
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Étape 1"
    );

    await runtime.elements.get("route-save").emit("click");

    assert.equal(saveCalls.length, 1);
    assert.equal(saveCalls[0].existingId, null);
    assert.equal(saveCalls[0].payload.mission_id, 7);
    assert.deepEqual(
        Array.from(
            saveCalls[0].payload.etapes,
            (step) => Array.from(step.commandes)
        ),
        [[22], [21], [21, 22]]
    );
    assert.equal(
        runtime.elements.get("route-planner-status").textContent,
        "Trajet 14 enregistré."
    );
    assert.deepEqual(runtime.fetchCalls, [
        "/api/admin/cartes/terres_neutres",
        "/api/cartes/terres_neutres/personnages"
    ]);
    assert.equal(
        runtime.elements.get("route-step-commandes-heading").textContent,
        "Étape 1"
    );
    assert.equal(runtime.elements.has("route-step-commandes-remove"), false);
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
    const movementController = runtime.movementControllers[0];
    movementController.saving = true;
    await runtime.modeButtons[1].emit("click");
    assert.equal(movementController.enabled, true);
    movementController.saving = false;
    movementController.selecting = true;
    await runtime.modeButtons[1].emit("click");
    assert.equal(movementController.enabled, false);
    assert.equal(movementController.selecting, false);
    let ordinaryEditClick = 0;
    runtime.gridCalls[0].interactionMode.onCellClick(
        { x: 1, y: 1 },
        {},
        { setSelectedCell() { ordinaryEditClick += 1; } }
    );
    assert.equal(ordinaryEditClick, 1);
    await runtime.modeButtons[0].emit("click");
    assert.equal(movementController.enabled, true);
    runtime.gridCalls[0].onSelectionChange({ x: 1, y: 1 });
    assert.deepEqual(
        runtime.selectedCellUpdates.at(-1).details.occupant,
        { id: 7, nom: "Ba", matricule: "121", x: 1, y: 1,
            image_url: "/static/images/LogoMR03.png", famille: null }
    );
    const previousCharacter = {
        id: 7,
        nom: "Ba",
        matricule: "121",
        x: 1,
        y: 1
    };
    const movedCharacter = {
        ...previousCharacter,
        x: 2,
        y: 1,
        plan: "terres_neutres"
    };
    movementController.onCharacterMoved(movedCharacter, previousCharacter);
    const updatedTokens = runtime.characterSets.at(-1);
    assert.equal(updatedTokens.length, 1);
    assert.equal(updatedTokens[0].id, 7);
    assert.equal(updatedTokens[0].x, 2);
    assert.equal(updatedTokens[0].y, 1);
    assert.equal(runtime.selectedCellUpdates.at(-1).cell.x, 2);
    assert.equal(runtime.selectedCellUpdates.at(-1).cell.y, 1);
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant.x, 2);
    const characterOnAnotherPlan = {
        ...movedCharacter,
        x: 1,
        y: 1,
        plan: "enfer"
    };
    movementController.onCharacterMoved(characterOnAnotherPlan, movedCharacter);
    assert.equal(runtime.characterSets.at(-1).length, 0);
    assert.equal(movementController.selectedCharacter, null);
    assert.equal(runtime.selectedCellUpdates.at(-1).details.occupant, null);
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
    assert.ok(runtime.roadOrientations.includes("flat"));
    assert.equal(runtime.roadOrientations.at(-1), "pointy");

    for (const code of ["paradis", "limbes", "terres_neutres"]) {
        runtime.mapSelector.value = code;
        await runtime.mapSelector.emit("change");
        await new Promise((resolve) => setImmediate(resolve));
        assert.ok(runtime.fetchCalls.includes(`/api/admin/cartes/${code}`));
        assert.equal(
            runtime.gridCalls.at(-1).orientation,
            code === "terres_neutres" ? "flat" : "pointy"
        );
    }
});

console.log("Map selection integration checks completed.");
