import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const root = new URL("../", import.meta.url);
const moduleContext = vm.createContext({
    document: {
        createElement() {
            return {
                getContext() {
                    return {
                        createRadialGradient() {
                            return { addColorStop() {} };
                        },
                        fillRect() {}
                    };
                }
            };
        }
    }
});

async function loadModule(filename, linker) {
    const url = new URL(filename, root);
    const source = await readFile(url, "utf8");
    const module = new vm.SourceTextModule(source, {
        context: moduleContext,
        identifier: url.href
    });
    await module.link(linker);
    await module.evaluate();
    return module;
}

const hexModule = await loadModule("static/hex-grid.js", async () => {
    throw new Error("hex-grid.js must not import other modules");
});
const terrainModule = await loadModule("static/terrain-catalog.js", async () => {
    throw new Error("terrain-catalog.js must not import other modules");
});
const routeModule = await loadModule(
    "static/route-finder.js",
    async (specifier) => {
        if (specifier === "./hex-grid.js") {
            return hexModule;
        }
        if (specifier === "./terrain-catalog.js") {
            return terrainModule;
        }
        throw new Error(`Unexpected module import: ${specifier}`);
    }
);
const hex = hexModule.namespace;
const routeFinder = routeModule.namespace;
const terrainCatalog = terrainModule.namespace;
let passedTests = 0;

function localize(value) {
    return JSON.parse(JSON.stringify(value));
}

async function test(name, run) {
    try {
        await run();
        passedTests += 1;
        console.log(`PASS ${name}`);
    } catch (error) {
        console.error(`FAIL ${name}`);
        console.error(error);
        process.exitCode = 1;
    }
}

function createRecordingContext() {
    const calls = [];
    return {
        calls,
        beginPath() {
            calls.push(["beginPath"]);
        },
        closePath() {
            calls.push(["closePath"]);
        },
        moveTo(x, y) {
            calls.push(["moveTo", x, y]);
        },
        lineTo(x, y) {
            calls.push(["lineTo", x, y]);
        },
        save() {},
        restore() {},
        stroke() {},
        fill() {
            calls.push(["fill"]);
        },
        arc() {},
        fillRect(...args) {
            calls.push(["fillRect", ...args]);
        },
        createPattern() {
            return {};
        },
        clip() {
            calls.push(["clip"]);
        }
    };
}

await test("new grids center their geometry after canvas sizing", () => {
    let activeResizeObserver;
    class TestCanvas {
        constructor() {
            this.listeners = new Map();
            this.bounds = {
                left: 20,
                top: 30,
                right: 20,
                bottom: 30,
                width: 0,
                height: 0
            };
            this.transforms = [];
            this.context = createRecordingContext();
            this.context.setTransform = (...transform) => {
                this.transforms.push(transform);
            };
        }

        getContext() {
            return this.context;
        }

        getBoundingClientRect() {
            return this.bounds;
        }

        addEventListener(type, listener) {
            const listeners = this.listeners.get(type) ?? [];
            listeners.push(listener);
            this.listeners.set(type, listeners);
        }

        setPointerCapture() {}

        setSize(width, height) {
            this.bounds = {
                ...this.bounds,
                width,
                height,
                right: this.bounds.left + width,
                bottom: this.bounds.top + height
            };
        }

        emit(type, event) {
            for (const listener of this.listeners.get(type) ?? []) {
                listener(event);
            }
        }
    }

    moduleContext.HTMLCanvasElement = TestCanvas;
    moduleContext.AbortController = AbortController;
    let isPhoneViewport = false;
    moduleContext.window = {
        devicePixelRatio: 1,
        matchMedia() {
            return { matches: isPhoneViewport };
        }
    };
    moduleContext.ResizeObserver = class {
        constructor(callback) {
            this.callback = callback;
            activeResizeObserver = this;
        }

        observe() {}
        disconnect() {}
    };

    const cases = [
        { columns: 4, rows: 3, orientation: "flat" },
        { columns: 22, rows: 14, orientation: "flat" },
        { columns: 3, rows: 2, orientation: "pointy" },
        { columns: 20, rows: 17, orientation: "pointy" }
    ];

    for (const gridOptions of cases) {
        const canvas = new TestCanvas();
        const grid = hex.createHexGrid(canvas, {
            ...gridOptions,
            hexRadius: 42
        });
        canvas.setSize(640, 420);
        activeResizeObserver.callback();

        const [, , , scaleY, offsetX, offsetY] = canvas.transforms.at(-1);
        const bounds = hex.getHexGridBounds(
            gridOptions.columns,
            gridOptions.rows,
            42,
            gridOptions.orientation
        );
        const centerX = (bounds.left + bounds.right) / 2;
        const centerY = (bounds.top + bounds.bottom) / 2;
        assert.equal(scaleY, 0.45);
        assert.equal(offsetX + centerX * scaleY, 320);
        assert.equal(offsetY + centerY * scaleY, 210);
        grid.dispose();
    }

    const canvas = new TestCanvas();
    const grid = hex.createHexGrid(canvas, {
        columns: 30,
        rows: 25,
        orientation: "flat",
        hexRadius: 42
    });
    canvas.setSize(640, 420);
    activeResizeObserver.callback();

    const pointerEvent = (clientX, clientY) => ({
        button: 0,
        pointerId: 1,
        clientX,
        clientY,
        offsetX: clientX - canvas.bounds.left,
        offsetY: clientY - canvas.bounds.top,
        preventDefault() {}
    });
    canvas.emit("pointerdown", pointerEvent(120, 130));
    canvas.emit("pointermove", pointerEvent(140, 140));
    canvas.emit("pointerup", pointerEvent(140, 140));

    const [, , , scaleY, offsetX, offsetY] = canvas.transforms.at(-1);
    const bounds = hex.getHexGridBounds(30, 25, 42, "flat");
    assert.equal(scaleY, 0.45);
    assert.equal(offsetX + ((bounds.left + bounds.right) / 2) * scaleY, 340);
    assert.equal(offsetY + ((bounds.top + bounds.bottom) / 2) * scaleY, 220);

    const [, , , previousZoom, previousOffsetX, previousOffsetY] = (
        canvas.transforms.at(-1)
    );
    const wheelAnchorMapX = (200 - previousOffsetX) / previousZoom;
    const wheelAnchorMapY = (150 - previousOffsetY) / previousZoom;
    canvas.emit("wheel", {
        deltaY: -1,
        offsetX: 200,
        offsetY: 150,
        clientX: 220,
        clientY: 180,
        preventDefault() {}
    });
    const [, , , zoomedScaleY, zoomedOffsetX, zoomedOffsetY] = (
        canvas.transforms.at(-1)
    );
    assert.equal(zoomedScaleY, 0.45 * 1.15);
    assert.ok(Math.abs((200 - zoomedOffsetX) / zoomedScaleY - wheelAnchorMapX) < 1e-9);
    assert.ok(Math.abs((150 - zoomedOffsetY) / zoomedScaleY - wheelAnchorMapY) < 1e-9);
    grid.dispose();

    function zoomOutUntilRecenter(isPhone) {
        isPhoneViewport = isPhone;
        const zoomOutCanvas = new TestCanvas();
        const zoomOutGrid = hex.createHexGrid(zoomOutCanvas, {
            columns: 100,
            rows: 100,
            hexRadius: 42,
            initialZoom: 0.6,
            recenterStartZoom: 0.6
        });
        zoomOutCanvas.setSize(640, 420);
        activeResizeObserver.callback();
        for (let step = 0; step < 7; step += 1) {
            zoomOutCanvas.emit("wheel", {
                deltaY: 1,
                offsetX: 150,
                offsetY: 100,
                clientX: 170,
                clientY: 130,
                preventDefault() {}
            });
        }

        const [, , , zoom, offsetX, offsetY] = zoomOutCanvas.transforms.at(-1);
        const bounds = hex.getHexGridBounds(100, 100, 42, "flat");
        const centeredOffsetX = (
            640 - (bounds.right - bounds.left) * zoom
        ) / 2 - bounds.left * zoom;
        const centeredOffsetY = (
            420 - (bounds.bottom - bounds.top) * zoom
        ) / 2 - bounds.top * zoom;
        zoomOutGrid.dispose();
        return Math.hypot(
            offsetX - centeredOffsetX,
            offsetY - centeredOffsetY
        );
    }

    const desktopDistanceFromCenter = zoomOutUntilRecenter(false);
    const phoneDistanceFromCenter = zoomOutUntilRecenter(true);
    assert.ok(
        phoneDistanceFromCenter > desktopDistanceFromCenter,
        "Phone maps should recenter later and more gently than desktop maps."
    );
    isPhoneViewport = false;

    const pinchCanvas = new TestCanvas();
    let cellClickCount = 0;
    const pinchGrid = hex.createHexGrid(pinchCanvas, {
        columns: 30,
        rows: 25,
        hexRadius: 42,
        minZoom: 0.1,
        maxZoom: 3,
        interactionMode: {
            onCellClick() {
                cellClickCount += 1;
            }
        }
    });
    pinchCanvas.setSize(640, 420);
    activeResizeObserver.callback();
    const touchEvent = (pointerId, clientX, clientY) => ({
        button: 0,
        pointerId,
        pointerType: "touch",
        clientX,
        clientY,
        offsetX: clientX - pinchCanvas.bounds.left,
        offsetY: clientY - pinchCanvas.bounds.top,
        preventDefault() {}
    });
    const [, , , initialPinchZoom, initialOffsetX, initialOffsetY] = (
        pinchCanvas.transforms.at(-1)
    );
    const anchorX = 250;
    const anchorY = 150;
    const anchoredMapX = (anchorX - initialOffsetX) / initialPinchZoom;
    const anchoredMapY = (anchorY - initialOffsetY) / initialPinchZoom;

    pinchCanvas.emit("pointerdown", touchEvent(1, 220, 180));
    pinchCanvas.emit("pointerdown", touchEvent(2, 320, 180));
    pinchCanvas.emit("pointermove", touchEvent(1, 195, 180));
    pinchCanvas.emit("pointermove", touchEvent(2, 345, 180));
    const [, , , pinchZoomIn, pinchOffsetX, pinchOffsetY] = (
        pinchCanvas.transforms.at(-1)
    );
    assert.equal(pinchZoomIn, initialPinchZoom * 1.5);
    assert.ok(Math.abs((anchorX - pinchOffsetX) / pinchZoomIn - anchoredMapX) < 1e-9);
    assert.ok(Math.abs((anchorY - pinchOffsetY) / pinchZoomIn - anchoredMapY) < 1e-9);

    pinchCanvas.emit("pointerup", touchEvent(1, 195, 180));
    pinchCanvas.emit("pointerup", touchEvent(2, 345, 180));
    assert.equal(cellClickCount, 0);

    pinchCanvas.emit("pointerdown", touchEvent(3, 220, 180));
    pinchCanvas.emit("pointerdown", touchEvent(4, 320, 180));
    pinchCanvas.emit("pointermove", touchEvent(4, 300, 180));
    const [, , , pinchZoomOut] = pinchCanvas.transforms.at(-1);
    assert.ok(pinchZoomOut < pinchZoomIn);
    pinchCanvas.emit("pointerup", touchEvent(3, 220, 180));
    pinchCanvas.emit("pointerup", touchEvent(4, 300, 180));

    pinchCanvas.emit("pointerdown", touchEvent(9, 220, 180));
    pinchCanvas.emit("pointerdown", touchEvent(10, 320, 180));
    pinchCanvas.emit("pointermove", touchEvent(10, 1000, 180));
    const [, , , maxPinchZoom] = pinchCanvas.transforms.at(-1);
    assert.equal(maxPinchZoom, 3);
    pinchCanvas.emit("pointerup", touchEvent(9, 220, 180));
    pinchCanvas.emit("pointerup", touchEvent(10, 1000, 180));

    pinchCanvas.emit("pointerdown", touchEvent(11, 220, 180));
    pinchCanvas.emit("pointerdown", touchEvent(12, 320, 180));
    pinchCanvas.emit("pointermove", touchEvent(12, 221, 180));
    const [, , , minPinchZoom] = pinchCanvas.transforms.at(-1);
    assert.equal(minPinchZoom, 0.1);
    pinchCanvas.emit("pointerup", touchEvent(11, 220, 180));
    pinchCanvas.emit("pointerup", touchEvent(12, 221, 180));

    pinchCanvas.emit("pointerdown", touchEvent(5, 200, 150));
    pinchCanvas.emit("pointerup", touchEvent(5, 200, 150));
    assert.equal(cellClickCount, 1);
    pinchGrid.dispose();

    const customCanvas = new TestCanvas();
    let customPointerDownCount = 0;
    let customPointerUpCount = 0;
    const customGrid = hex.createHexGrid(customCanvas, {
        columns: 30,
        rows: 25,
        interactionMode: {
            getPointerBehavior() {
                return "custom";
            },
            onPointerDown() {
                customPointerDownCount += 1;
            },
            onPointerUp() {
                customPointerUpCount += 1;
            }
        }
    });
    customCanvas.setSize(640, 420);
    activeResizeObserver.callback();
    const customTouchEvent = (pointerId, clientX, clientY) => ({
        ...touchEvent(pointerId, clientX, clientY),
        offsetX: clientX - customCanvas.bounds.left,
        offsetY: clientY - customCanvas.bounds.top
    });
    customCanvas.emit("pointerdown", customTouchEvent(6, 220, 180));
    customCanvas.emit("pointerdown", customTouchEvent(7, 320, 180));
    assert.equal(customPointerDownCount, 0);
    customCanvas.emit("pointerup", customTouchEvent(6, 220, 180));
    customCanvas.emit("pointerup", customTouchEvent(7, 320, 180));
    customCanvas.emit("pointerdown", customTouchEvent(8, 220, 180));
    customCanvas.emit("pointerup", customTouchEvent(8, 220, 180));
    assert.equal(customPointerDownCount, 1);
    assert.equal(customPointerUpCount, 1);
    customGrid.dispose();
});

function getCost(availableCells, cell) {
    const terrain = availableCells.get(`${cell.x};${cell.y}`);
    if (!terrain) {
        return null;
    }
    return terrainCatalog.TERRAIN_CATALOG.find(
        (entry) => entry.code === terrain.terrainCode
    ).entryCost;
}

function findDijkstraCost(start, end, availableCells, orientation) {
    const startKey = `${start.x};${start.y}`;
    const endKey = `${end.x};${end.y}`;
    const costs = new Map([[startKey, 0]]);
    const frontier = new Set([startKey]);

    while (frontier.size > 0) {
        let currentKey = null;
        let currentCost = Infinity;
        for (const key of frontier) {
            if (costs.get(key) < currentCost) {
                currentKey = key;
                currentCost = costs.get(key);
            }
        }
        frontier.delete(currentKey);
        if (currentKey === endKey) {
            return currentCost;
        }

        const [x, y] = currentKey.split(";").map(Number);
        for (const neighbor of hex.getHexNeighborCoordinates(
            { x, y },
            orientation
        )) {
            const entryCost = getCost(availableCells, neighbor);
            if (entryCost === null) {
                continue;
            }
            const neighborKey = `${neighbor.x};${neighbor.y}`;
            const nextCost = currentCost + entryCost;
            if (nextCost < (costs.get(neighborKey) ?? Infinity)) {
                costs.set(neighborKey, nextCost);
                frontier.add(neighborKey);
            }
        }
    }
    return null;
}

function legacyFlatHit(mapX, mapY, columns, rows, radius) {
    const height = Math.sqrt(3) * radius;
    const columnStep = radius * 1.5;
    const originX = radius;
    const originY = height / 2;
    const firstColumn = Math.max(
        0,
        Math.ceil((mapX - originX - radius) / columnStep)
    );
    const lastColumn = Math.min(
        columns - 1,
        Math.floor((mapX - originX + radius) / columnStep)
    );
    for (let x = firstColumn; x <= lastColumn; x += 1) {
        const columnY = originY + (x % 2) * height * 0.5;
        const firstRow = Math.max(
            0,
            Math.ceil((mapY - columnY - height * 0.5) / height)
        );
        const lastRow = Math.min(
            rows - 1,
            Math.floor((mapY - columnY + height * 0.5) / height)
        );
        for (let y = firstRow; y <= lastRow; y += 1) {
            const centerX = radius + x * radius * 1.5;
            const centerY = height / 2 + y * height + (x % 2) * height / 2;
            const relativeX = Math.abs(mapX - centerX);
            const relativeY = Math.abs(mapY - centerY);
            const horizontalLimit = radius - relativeY / Math.sqrt(3);
            if (
                relativeY <= height * 0.5
                && relativeX <= horizontalLimit
            ) {
                return { x, y };
            }
        }
    }
    return null;
}

await test("orientation metrics retain the exact flat-grid measurements", () => {
    const radius = 42;
    const flat = hex.getHexGridMetrics(radius, hex.HEX_GRID_ORIENTATION.FLAT);
    assert.equal(flat.hexWidth, 84);
    assert.equal(flat.hexHeight, Math.sqrt(3) * radius);
    assert.equal(flat.columnStep, 63);
    assert.equal(flat.rowStep, Math.sqrt(3) * radius);
    assert.deepEqual(
        localize(hex.getHexCellCenter({ x: 2, y: 3 }, radius)),
        {
            x: 168,
            y: Math.sqrt(3) * radius / 2 + 3 * Math.sqrt(3) * radius
        }
    );
    assert.deepEqual(
        localize(hex.getHexGridBounds(4, 3, radius)),
        {
            left: 0,
            right: 42 + 3 * 63 + 42,
            top: 0,
            bottom: 7 * Math.sqrt(3) * radius / 2
        }
    );
    assert.equal(
        hex.getMapOrientation("terres_neutres"),
        hex.HEX_GRID_ORIENTATION.FLAT
    );
});

await test("pointy-grid dimensions and centers rotate the cell spacing", () => {
    const radius = 42;
    const pointy = hex.getHexGridMetrics(radius, hex.HEX_GRID_ORIENTATION.POINTY);
    assert.equal(pointy.hexWidth, Math.sqrt(3) * radius);
    assert.equal(pointy.hexHeight, 84);
    assert.equal(pointy.columnStep, Math.sqrt(3) * radius);
    assert.equal(pointy.rowStep, 63);
    assert.deepEqual(
        localize(hex.getHexCellCenter({ x: 2, y: 3 }, radius, "pointy")),
        {
            x: Math.sqrt(3) * radius * 3,
            y: 42 + 3 * 63
        }
    );
    assert.deepEqual(
        localize(hex.getHexGridBounds(4, 3, radius, "pointy")),
        {
            left: 0,
            right: 4 * Math.sqrt(3) * radius,
            top: 0,
            bottom: 42 + 2 * 63 + 42
        }
    );
    for (const mapCode of ["enfer", "paradis", "limbes"]) {
        assert.equal(hex.getMapOrientation(mapCode), "pointy");
    }
});

await test("pixel hit testing round-trips cell centers on both orientations", () => {
    for (const orientation of ["flat", "pointy"]) {
        for (let x = 0; x < 6; x += 1) {
            for (let y = 0; y < 5; y += 1) {
                const center = hex.getHexCellCenter(
                    { x, y },
                    42,
                    orientation
                );
                assert.deepEqual(
                    localize(hex.getHexCellAt(
                        center.x,
                        center.y,
                        6,
                        5,
                        42,
                        orientation
                    )),
                    { x, y }
                );
            }
        }
        assert.equal(        localize(hex.getHexCellAt(-100, -100, 6, 5, 42, orientation)), null);
    }
});

await test("flat-grid hit testing matches the previous pixel-to-cell mapping", () => {
    const columns = 8;
    const rows = 7;
    const radius = 42;
    for (let mapY = -8; mapY < 600; mapY += 7) {
        for (let mapX = -8; mapX < 800; mapX += 7) {
            assert.deepEqual(
                localize(hex.getHexCellAt(mapX, mapY, columns, rows, radius)),
                legacyFlatHit(mapX, mapY, columns, rows, radius)
            );
        }
    }
});

await test("pointy-grid hit testing matches its rendered hex polygons", () => {
    const columns = 6;
    const rows = 5;
    const radius = 42;
    const orientation = "pointy";
    const { hexWidth, hexHeight } = hex.getHexGridMetrics(
        radius,
        orientation
    );
    const bounds = hex.getHexGridBounds(
        columns,
        rows,
        radius,
        orientation
    );
    for (let mapY = -4; mapY <= bounds.bottom + 4; mapY += 7) {
        for (let mapX = -4; mapX <= bounds.right + 4; mapX += 7) {
            let expected = null;
            for (let y = 0; y < rows && !expected; y += 1) {
                for (let x = 0; x < columns; x += 1) {
                    const center = hex.getHexCellCenter(
                        { x, y },
                        radius,
                        orientation
                    );
                    const relativeX = Math.abs(mapX - center.x);
                    const relativeY = Math.abs(mapY - center.y);
                    if (
                        relativeX <= hexWidth / 2
                        && relativeY <= radius - relativeX / Math.sqrt(3)
                    ) {
                        expected = { x, y };
                        break;
                    }
                }
            }
            assert.deepEqual(
                localize(hex.getHexCellAt(
                    mapX,
                    mapY,
                    columns,
                    rows,
                    radius,
                    orientation
                )),
                expected
            );
        }
    }
    assert.equal(hexHeight, radius * 2);
});

await test("six-neighbor relationships and logical distances match each orientation", () => {
    const flatNeighbors = localize(
        hex.getHexNeighborCoordinates({ x: 2, y: 3 })
    );
    assert.deepEqual(flatNeighbors, [
        { x: 2, y: 2 },
        { x: 2, y: 4 },
        { x: 1, y: 3 },
        { x: 1, y: 2 },
        { x: 3, y: 3 },
        { x: 3, y: 2 }
    ]);

    for (const orientation of ["flat", "pointy"]) {
        const cell = { x: 3, y: 4 };
        const neighbors = hex.getHexNeighborCoordinates(cell, orientation);
        assert.equal(new Set(neighbors.map(({ x, y }) => `${x};${y}`)).size, 6);
        for (const neighbor of neighbors) {
            assert.equal(hex.getHexDistance(cell, neighbor, orientation), 1);
            assert.ok(
                hex.getHexNeighborCoordinates(neighbor, orientation).some(
                    (candidate) => (
                        candidate.x === cell.x && candidate.y === cell.y
                    )
                )
            );
        }
    }
});

await test("hexagon paths and road/city/forest drawing use orientation geometry", () => {
    for (const orientation of ["flat", "pointy"]) {
        const context = createRecordingContext();
        const radius = 42;
        const metrics = hex.getHexGridMetrics(radius, orientation);
        const center = hex.getHexCellCenter({ x: 2, y: 2 }, radius, orientation);
        const geometry = {
            ...metrics,
            centerX: center.x,
            centerY: center.y,
            radius,
            width: metrics.hexWidth,
            height: metrics.hexHeight,
            orientation
        };
        hex.traceHexagonPath(context, geometry);
        const firstPoint = context.calls.find((call) => call[0] === "moveTo");
        assert.deepEqual(
            firstPoint.slice(1),
            orientation === "flat"
                ? [center.x - radius, center.y]
                : [center.x, center.y - metrics.hexHeight / 2]
        );

        const snowContext = createRecordingContext();
        hex.drawSnowTexture(snowContext, geometry, 1);
        let finalPathStart = -1;
        snowContext.calls.forEach((call, index) => {
            if (call[0] === "beginPath") {
                finalPathStart = index;
            }
        });
        const expectedSnowPath = createRecordingContext();
        hex.traceHexagonPath(expectedSnowPath, geometry);
        assert.deepEqual(
            snowContext.calls.slice(finalPathStart),
            expectedSnowPath.calls,
            "snow texture must leave the active hexagon path in its map orientation"
        );

        const paintedCells = new Map([
            ["3;2", { terrainCode: "road", variant: 1 }],
            ["4;2", { terrainCode: "road", variant: 1 }],
            ["5;2", { terrainCode: "city", variant: 1 }]
        ]);
        const roadContext = createRecordingContext();
        hex.drawRoadNetwork(roadContext, paintedCells, radius, orientation);
        assert.ok(roadContext.calls.some((call) => call[0] === "fillRect"));
        assert.ok(roadContext.calls.some((call) => call[0] === "lineTo"));

        for (const terrainCode of ["forest", "deep_forest"]) {
            const forestContext = createRecordingContext();
            hex.drawForestTrees(
                forestContext,
                geometry,
                terrainCode,
                1,
                "#456d49"
            );
            assert.ok(
                forestContext.calls.some((call) => call[0] === "fill"),
                `${terrainCode} should render tree shapes`
            );
        }
    }
});

await test("A* route costs equal Dijkstra on weighted grids in both orientations", () => {
    const terrainCodes = ["plain", "desert", "forest", "deep_forest", "road"];
    const availableCells = vm.runInContext("new Map()", moduleContext);
    for (let x = 0; x < 9; x += 1) {
        for (let y = 0; y < 8; y += 1) {
            if ((x * 7 + y * 11) % 13 === 0 && x > 0 && y > 0) {
                continue;
            }
            availableCells.set(`${x};${y}`, {
                terrainCode: terrainCodes[(x * 3 + y * 2) % terrainCodes.length],
                variant: 1
            });
        }
    }
    const start = { x: 0, y: 0 };
    const end = { x: 8, y: 7 };

    for (const orientation of ["flat", "pointy"]) {
        const directLine = hex.getDirectHexLine(start, end, orientation);
        assert.equal(
            directLine.length,
            hex.getHexDistance(start, end, orientation) + 1
        );
        for (let index = 1; index < directLine.length; index += 1) {
            assert.equal(
                hex.getHexDistance(
                    directLine[index - 1],
                    directLine[index],
                    orientation
                ),
                1
            );
        }
        const route = routeFinder.findOptimalRoute(
            start,
            end,
            availableCells,
            orientation
        );
        assert.ok(route);
        assert.equal(
            route.totalCost,
            findDijkstraCost(start, end, availableCells, orientation)
        );
        for (let index = 1; index < route.cells.length; index += 1) {
            assert.equal(
                hex.getHexDistance(
                    route.cells[index - 1],
                    route.cells[index],
                    orientation
                ),
                1
            );
        }
    }
});

await test("routes through ordered points use optimal connected segments", () => {
    const availableCells = vm.runInContext("new Map()", moduleContext);
    for (let x = 0; x < 5; x += 1) {
        for (let y = 0; y < 5; y += 1) {
            availableCells.set(`${x};${y}`, { terrainCode: "plain" });
        }
    }

    const points = [
        { x: 0, y: 0 },
        { x: 2, y: 1 },
        { x: 4, y: 3 },
    ];
    const route = routeFinder.findOptimalRouteThroughPoints(
        points,
        availableCells,
        "flat"
    );

    assert.ok(route);
    assert.equal(route.cells[0].x, points[0].x);
    assert.equal(route.cells[0].y, points[0].y);
    assert.equal(route.cells[route.cells.length - 1].x, points[2].x);
    assert.equal(route.cells[route.cells.length - 1].y, points[2].y);
    assert.ok(route.cells.some((cell) => (
        cell.x === points[1].x && cell.y === points[1].y
    )));
    assert.equal(route.totalCost, route.cells.length - 1);
    for (let index = 1; index < route.cells.length; index += 1) {
        assert.equal(
            hex.getHexDistance(route.cells[index - 1], route.cells[index], "flat"),
            1
        );
    }

    assert.equal(
        routeFinder.findOptimalRouteThroughPoints(
            [points[0], points[1]],
            vm.runInContext("new Map()", moduleContext),
            "flat"
        ),
        null
    );
});

console.log(`${passedTests} geometry and pathfinding tests passed.`);
