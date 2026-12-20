import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const source = await readFile(
    new URL("../static/route-step-markers.js", import.meta.url),
    "utf8"
);
const context = vm.createContext({});
const hexGridModule = new vm.SourceTextModule(
    "export function getHexCellCenter(point) { return point; }",
    { context, identifier: "hex-grid.js" }
);
const markersModule = new vm.SourceTextModule(source, {
    context,
    identifier: "route-step-markers.js"
});
await markersModule.link(async (specifier) => {
    assert.equal(specifier, "./hex-grid.js");
    return hexGridModule;
});
await markersModule.evaluate();

const strokes = [];
const drawingContext = {
    save() {},
    restore() {},
    beginPath() {},
    moveTo() {},
    lineTo() {},
    stroke() {
        strokes.push({
            color: this.currentStrokeStyle,
            width: this.currentLineWidth,
            lineCap: this.lineCap,
            lineJoin: this.lineJoin
        });
    },
    set strokeStyle(value) {
        this.currentStrokeStyle = value;
    },
    set lineWidth(value) {
        this.currentLineWidth = value;
    }
};

const radius = 42;
markersModule.namespace.drawRoutePath(
    drawingContext,
    [{ x: 0, y: 0 }, { x: 1, y: 1 }],
    radius,
    "flat"
);

assert.deepEqual(strokes, [
    {
        color: "#11161e",
        width: radius * 0.3,
        lineCap: "round",
        lineJoin: "round"
    },
    {
        color: "#41d66f",
        width: radius * 0.19,
        lineCap: "round",
        lineJoin: "round"
    }
]);

console.log("Shared route path styling checks passed.");
