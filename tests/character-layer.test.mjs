import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const root = new URL("../", import.meta.url);
const moduleContext = vm.createContext({
    Image: class {
        constructor() {
            this.complete = true;
            this.naturalWidth = 180;
            this.naturalHeight = 100;
        }
        addEventListener() {}
    },
    document: {
        createElement() {
            return { getContext() { return {}; } };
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
const characterModule = await loadModule(
    "static/character-layer.js",
    async (specifier) => {
        if (specifier === "./hex-grid.js") {
            return hexModule;
        }
        throw new Error(`Unexpected module import: ${specifier}`);
    }
);
const hex = hexModule.namespace;
const createCharacterLayer = characterModule.namespace.createCharacterLayer;
const radius = 42;
const minZoom = 0.1;
const maxZoom = 3;
const recenterStartZoom = 0.6 / (1.15 ** 2);
const arcs = [];
const drawCalls = [];
const borderWidths = [];
const borderColors = [];
const hexPaths = [];
const context = {
    save() {},
    restore() {},
    beginPath() {
        hexPaths.push([]);
    },
    moveTo(...args) {
        hexPaths.at(-1)?.push(["moveTo", ...args]);
    },
    lineTo(...args) {
        hexPaths.at(-1)?.push(["lineTo", ...args]);
    },
    closePath() {
        hexPaths.at(-1)?.push(["closePath"]);
    },
    arc(...args) {
        arcs.push(args);
    },
    clip() {},
    drawImage(...args) {
        drawCalls.push(args);
    },
    fillRect() {},
    stroke() {},
    set lineWidth(value) {
        borderWidths.push(value);
    },
    set strokeStyle(value) {
        borderColors.push(value);
    }
};

function render(layer, zoom, orientation) {
    arcs.length = 0;
    drawCalls.length = 0;
    borderWidths.length = 0;
    borderColors.length = 0;
    layer.draw(context, {
        hexRadius: radius,
        zoom,
        orientation,
        minZoom,
        maxZoom,
        recenterStartZoom
    });
    if (arcs.length === 0) {
        return null;
    }
    const center = hex.getHexCellCenter({ x: 2, y: 3 }, radius, orientation);
    assert.deepEqual(arcs[0].slice(0, 2), [center.x, center.y]);
    assert.deepEqual(arcs[1].slice(0, 2), [center.x, center.y]);
    return {
        outerRadius: arcs[1][2] + borderWidths[0] / 2,
        screenRadius: (arcs[1][2] + borderWidths[0] / 2) * zoom
    };
}

const layer = createCharacterLayer();
layer.setRedraw(() => {});
layer.setPersonnages([{
    x: 2,
    y: 3,
    image_url: "portrait.png",
    famille: "Héros"
}]);

const maxZoomToken = render(layer, maxZoom, "flat");
const apothem = Math.sqrt(3) * radius / 2;
const previousMaxRadius = apothem / (maxZoom ** 1.5) - 1.5 / maxZoom;
assert.ok(
    Math.abs(maxZoomToken.outerRadius / previousMaxRadius - 2) < 1e-10,
    "Maximum-zoom token diameter must be exactly double its previous size."
);

assert.equal(drawCalls[0][1], 40);
assert.equal(drawCalls[0][3], 100);
assert.equal(drawCalls[0][4], 100);

const atRecenteringThreshold = render(layer, recenterStartZoom, "flat");
const belowRecenteringThreshold = render(
    layer,
    recenterStartZoom - 0.01,
    "flat"
);
const expectedThresholdScreenRadius = (
    apothem - 1.5 / recenterStartZoom
) * recenterStartZoom;
assert.ok(
    Math.abs(
        atRecenteringThreshold.screenRadius - expectedThresholdScreenRadius
    ) < 1e-10
);
assert.ok(
    belowRecenteringThreshold.screenRadius
        > atRecenteringThreshold.screenRadius,
    "Token growth must begin smoothly below the recentering threshold."
);
assert.ok(
    belowRecenteringThreshold.screenRadius
        - atRecenteringThreshold.screenRadius < 0.2,
    "Token size must remain continuous across the recentering threshold."
);
assert.ok(
    Math.abs(
        (18.5 - expectedThresholdScreenRadius)
            / (22 - expectedThresholdScreenRadius)
            - 0.5
    ) < 0.001,
    "Zoom-out growth amplitude must be reduced by half."
);

for (const orientation of ["flat", "pointy"]) {
    const minimumZoomToken = render(layer, minZoom, orientation);
    assert.ok(
        Math.abs(minimumZoomToken.screenRadius - 18.5) < 1e-9,
        "Token diameter at minimum zoom must be 37 CSS pixels."
    );
}

const defaultPortraitLayer = createCharacterLayer();
defaultPortraitLayer.setRedraw(() => {});
defaultPortraitLayer.setPersonnages([{ x: 2, y: 3 }]);
render(defaultPortraitLayer, 1, "pointy");
assert.equal(borderColors[0], "#000000");

const clanBorderLayer = createCharacterLayer();
clanBorderLayer.setRedraw(() => {});
clanBorderLayer.setPersonnages([{
    x: 2,
    y: 3,
    image_url: "/static/images/LogoMR03.png",
    famille: "Soldats"
}]);
render(clanBorderLayer, 1, "pointy");
assert.equal(borderColors[0], "#228B22");

const portalLayer = createCharacterLayer();
portalLayer.setRedraw(() => {});
portalLayer.setPersonnages([{
    x: 2,
    y: 3,
    clan: "Portail",
    image_url: "https://www.angemoniaque.com/files/contenu/camp/entite/portail/1.png"
}]);
hexPaths.length = 0;
drawCalls.length = 0;
borderColors.length = 0;
render(portalLayer, 1, "flat");
assert.equal(borderColors[0], "#F48FB1");
assert.ok(hexPaths.length >= 2, "Portal should be clipped and bordered by hexagon paths.");
assert.equal(drawCalls.length, 1);
assert.equal(drawCalls[0][1], 40);
assert.equal(drawCalls[0][3], 100);

const form = await readFile(new URL("templates/admin_personnage_form.html", root), "utf8");
const styles = await readFile(new URL("static/style.css", root), "utf8");
const catalog = await readFile(new URL("database/personnage_catalog.py", root), "utf8");
assert.match(catalog, /CLANS = \([^)]*"Portail"/);
assert.equal((catalog.match(/camp\/entite\/portail\/[1-4]\.png/g) ?? []).length, 4);
assert.match(catalog, /camp\/entite\/portail\/4\.png/);
assert.match(form, /id="character-portrait-edit"[^>]*\{% if not clan %\}hidden\{% endif %\}/);
assert.match(form, /previewFrame\.style\.borderColor = "transparent"/);
assert.match(form, /Portail: "#F48FB1"/);
assert.match(form, /Portail: "https:\/\/www\.angemoniaque\.com\/files\/contenu\/camp\/entite\/portail\/1\.png"/);
assert.match(styles, /\.character-portrait-editor \[hidden\]\s*\{\s*display:\s*none;/);
assert.match(styles, /data-clan="Portail"/);

console.log("Character layer behavior checks passed.");
