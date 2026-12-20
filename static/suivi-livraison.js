import {
    createHexGrid,
    getHexCellCenter,
    getMapOrientation,
    drawDesertTexture,
    drawForestTrees,
    drawMountain,
    drawPlainMarks,
    drawRoadNetwork,
    drawSnowTexture,
    traceHexagonPath
} from "./hex-grid.js?v=mobile-recenter-v1";
import {
    getTerrainByCode,
    getTerrainVariants,
    TERRAIN_CATALOG
} from "./terrain-catalog.js";
import {
    findOptimalRouteThroughPoints
} from "./route-finder.js?v=route-through-points-v1";
import { createCharacterLayer } from "./character-layer.js?v=public-clan-border";
import { createSelectedCellPanel } from "./selected-cell-panel.js";
import {
    drawRoutePath,
    drawRouteStepDiamonds,
    drawRouteStepNumbers
} from "./route-step-markers.js?v=route-path-v1";

const planner = document.querySelector(".route-planner");
const canvas = document.getElementById("route-grid");
const routeSteps = document.getElementById("public-route-steps");

if (planner instanceof HTMLElement && canvas instanceof HTMLCanvasElement) {
    const reference = planner.dataset.reference;
    const variantColors = new Map(
        TERRAIN_CATALOG.map((terrain) => [
            terrain.code,
            new Map(
                getTerrainVariants(terrain.code).map((variant) => [
                    variant.number,
                    variant.color
                ])
            )
        ])
    );

    async function initialize() {
        const response = await fetch(
            `/api/suivi-livraison?ref=${encodeURIComponent(reference)}`,
            { headers: { Accept: "application/json" }, credentials: "same-origin" }
        );
        if (!response.ok) {
            throw new Error("Le suivi cartographique est indisponible.");
        }
        const data = await response.json();
        const mapData = data.carte;
        const orientation = getMapOrientation(mapData.code);
        const mapEtapes = data.etapes.filter(
            (step) => step.carte_id === mapData.id
        );
        const intermediateSteps = mapEtapes.slice(1, -1);
        const availableCells = new Map(
            mapData.cases.map((cell) => [
                `${cell.x};${cell.y}`,
                { terrainCode: cell.terrain_code }
            ])
        );
        const route = findOptimalRouteThroughPoints(
            mapEtapes,
            availableCells,
            orientation
        );

        const paintedCells = new Map();
        for (const cell of mapData.cases) {
            paintedCells.set(`${cell.x};${cell.y}`, {
                terrainCode: cell.terrain_code,
                variant: cell.variant
            });
        }

        const charactersByCell = new Map();
        for (const character of data.personnages) {
            charactersByCell.set(`${character.x};${character.y}`, character);
        }

        const characterLayer = createCharacterLayer();
        characterLayer.setPersonnages(data.personnages);
        const updateSelectedCellPanel = createSelectedCellPanel(
            document.querySelector(".map-cell-details")
        );

        function getCellDetails(cell) {
            if (!cell) return null;
            const paint = paintedCells.get(`${cell.x};${cell.y}`);
            const terrain = paint ? getTerrainByCode(paint.terrainCode) : null;
            const occupant = charactersByCell.get(`${cell.x};${cell.y}`);
            return {
                terrainName: terrain?.name ?? "Non défini",
                entryCostLabel: terrain
                    ? `${terrain.entryCost.toLocaleString("fr-FR")} PM`
                    : "—",
                variant: paint?.variant,
                occupant: occupant ?? null
            };
        }

        function drawRoute(context, radius, routeOrientation) {
            if (route) {
                drawRoutePath(context, route.cells, radius, routeOrientation);
            }
        }

        function drawEndpointFlag(
            context,
            step,
            radius,
            label,
            color,
            routeOrientation,
            horizontalOffset = 0
        ) {
            const center = getHexCellCenter(step, radius, routeOrientation);
            const poleX = center.x + horizontalOffset;
            const poleTop = center.y - radius * 1.4;
            const flagWidth = radius * 1.12;
            const flagHeight = radius * 0.66;
            const flagTop = poleTop + radius * 0.18;
            const wave = flagHeight * 0.1;
            const edge = (progress) => poleX + flagWidth * progress;

            context.save();
            context.lineCap = "round";
            context.lineJoin = "round";
            context.beginPath();
            context.moveTo(poleX, center.y);
            context.lineTo(poleX, poleTop);
            context.strokeStyle = "#70777d";
            context.lineWidth = radius * 0.2;
            context.stroke();
            context.strokeStyle = "#ffffff";
            context.lineWidth = radius * 0.13;
            context.stroke();

            context.beginPath();
            context.moveTo(poleX, flagTop);
            context.quadraticCurveTo(edge(0.25), flagTop - wave, edge(0.5), flagTop);
            context.quadraticCurveTo(edge(0.75), flagTop + wave, edge(1), flagTop);
            context.quadraticCurveTo(
                edge(0.93),
                flagTop + flagHeight * 0.5,
                edge(1),
                flagTop + flagHeight
            );
            context.quadraticCurveTo(
                edge(0.75),
                flagTop + flagHeight + wave,
                edge(0.5),
                flagTop + flagHeight
            );
            context.quadraticCurveTo(
                edge(0.25),
                flagTop + flagHeight - wave,
                poleX,
                flagTop + flagHeight
            );
            context.closePath();
            context.fillStyle = color;
            context.fill();
            context.strokeStyle = "#3e454b";
            context.lineWidth = radius * 0.06;
            context.stroke();

            const finialSize = radius * 0.15;
            context.beginPath();
            context.moveTo(poleX, poleTop - finialSize);
            context.lineTo(poleX + finialSize, poleTop);
            context.lineTo(poleX, poleTop + finialSize);
            context.lineTo(poleX - finialSize, poleTop);
            context.closePath();
            context.fillStyle = "#ffffff";
            context.fill();
            context.strokeStyle = "#70777d";
            context.lineWidth = radius * 0.025;
            context.stroke();

            context.fillStyle = "#ffffff";
            context.strokeStyle = "rgba(35, 38, 42, 0.85)";
            context.lineWidth = radius * 0.055;
            context.font = `bold ${radius * 0.43}px Arial, sans-serif`;
            context.textAlign = "center";
            context.textBaseline = "middle";
            context.strokeText(label, poleX + flagWidth / 2, flagTop + flagHeight / 2);
            context.fillText(label, poleX + flagWidth / 2, flagTop + flagHeight / 2);
            context.restore();
        }

        function drawEndpointFlags(context, radius, routeOrientation) {
            if (mapEtapes.length === 0) return;
            const first = mapEtapes[0];
            const last = mapEtapes[mapEtapes.length - 1];
            const sameCell = first.x === last.x && first.y === last.y;
            drawEndpointFlag(
                context,
                first,
                radius,
                "D",
                "#2477d4",
                routeOrientation,
                sameCell ? -radius * 0.35 : 0
            );
            drawEndpointFlag(
                context,
                last,
                radius,
                "A",
                "#c93636",
                routeOrientation,
                sameCell ? radius * 0.35 : 0
            );
        }

        const courier = data.personnages.find((character) => character.clan !== "Portail");
        const firstStep = data.etapes[0];
        const fallbackPoint = firstStep
            ? { x: firstStep.x, y: firstStep.y }
            : null;
        const initialPoint = courier
            ? { x: courier.x, y: courier.y }
            : fallbackPoint;
        const zoomFactor = 1.15;
        const initialZoom = (
            window.matchMedia("(max-width: 700px)").matches ? 1.05 : 1.3
        ) / (zoomFactor ** 4);

        const grid = createHexGrid(canvas, {
            columns: mapData.largeur,
            rows: mapData.hauteur,
            orientation,
            hexRadius: 42,
            minZoom: 0.1,
            maxZoom: 3,
            zoomFactor,
            initialZoom,
            initialCenter: initialPoint,
            recenterStartZoom: 0.6,
            coordinateZoomThreshold: 0.75,
            interactionBlockers: [document.querySelector(".canvas-overlays")],
            showCoordinates: false,
            interactionMode: {
                onCellClick(cell, event, api) {
                    api.setSelectedCell(cell, event);
                }
            },
            onCellRender(context, cell) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) return;
                context.fillStyle = variantColors
                    .get(paint.terrainCode)
                    ?.get(paint.variant);
                context.fill();
            },
            onCellDecoration(context, cell, geometry) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) return;
                if (paint.terrainCode === "desert") {
                    drawDesertTexture(context, geometry, cell);
                } else if (paint.terrainCode === "snow") {
                    drawSnowTexture(context, geometry, paint.variant);
                } else if (
                    paint.terrainCode === "plain"
                    && (paint.variant === 2 || paint.variant === 4)
                ) {
                    drawPlainMarks(context, geometry, paint.variant);
                }
            },
            onMapOverlay(context, {
                hexRadius,
                orientation: overlayOrientation,
                zoom,
                minZoom,
                maxZoom,
                recenterStartZoom
            }) {
                drawRoadNetwork(context, paintedCells, hexRadius, orientation);
                drawRoute(context, hexRadius, overlayOrientation);
                drawRouteStepDiamonds(
                    context,
                    intermediateSteps,
                    hexRadius,
                    overlayOrientation
                );
                characterLayer.draw(context, {
                    hexRadius,
                    orientation: overlayOrientation,
                    zoom,
                    minZoom,
                    maxZoom,
                    recenterStartZoom
                });
                drawEndpointFlags(context, hexRadius, overlayOrientation);
                drawRouteStepNumbers(
                    context,
                    intermediateSteps,
                    hexRadius,
                    overlayOrientation,
                    zoom
                );
            },
            onCellOverlay(context, cell, geometry) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) return;
                if (paint.terrainCode === "mountain") {
                    drawMountain(context, geometry);
                } else if (
                    paint.terrainCode === "forest"
                    || paint.terrainCode === "deep_forest"
                ) {
                    drawForestTrees(
                        context,
                        geometry,
                        paint.terrainCode,
                        paint.variant,
                        variantColors.get(paint.terrainCode).get(paint.variant)
                    );
                }
            },
            onSelectionChange(cell) {
                updateSelectedCellPanel(cell, getCellDetails(cell));
            }
        });

        if (routeSteps instanceof HTMLElement) {
            routeSteps.replaceChildren();
            data.etapes.forEach((step, index) => {
                const isDeparture = index === 0;
                const isArrival = index === data.etapes.length - 1;
                const item = document.createElement("article");
                item.className = "public-route-step";
                const heading = document.createElement("div");
                heading.className = "public-route-step-heading";
                const symbols = document.createElement("span");
                symbols.className = "public-route-step-symbols";
                if (isDeparture) {
                    symbols.append(createEndpointFlagSymbol("D", "departure"));
                }
                if (!isDeparture && !isArrival) {
                    const diamond = document.createElement("span");
                    diamond.className = "public-route-step-diamond";
                    diamond.setAttribute("aria-hidden", "true");
                    symbols.append(diamond);
                }
                if (isArrival) {
                    symbols.append(createEndpointFlagSymbol("A", "arrival"));
                }
                const title = document.createElement("h3");
                title.textContent = isDeparture && isArrival
                    ? "Départ / Arrivée"
                    : isDeparture
                        ? "Départ"
                        : isArrival
                            ? "Arrivée"
                            : `Étape ${index}`;
                heading.append(symbols, title);
                item.append(heading);
                if (step.commentaire) {
                    const comment = document.createElement("p");
                    comment.className = "public-route-step-comment";
                    comment.textContent = step.commentaire;
                    item.append(comment);
                }
                routeSteps.append(item);
            });
        }

        canvas.setAttribute(
            "aria-label",
            `Carte ${mapData.nom}, quadrillage hexagonal de ${mapData.largeur} colonnes et ${mapData.hauteur} lignes`
        );
        grid.redraw();
    }

    initialize().catch((error) => {
        if (routeSteps instanceof HTMLElement) {
            routeSteps.textContent = error.message;
        }
    });
}

function createEndpointFlagSymbol(label, kind) {
    const svgNamespace = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNamespace, "svg");
    svg.setAttribute("class", `public-route-step-flag public-route-step-flag--${kind}`);
    svg.setAttribute("viewBox", "-8 -66 60 72");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");

    const poleOutline = document.createElementNS(svgNamespace, "path");
    poleOutline.setAttribute("d", "M0 0 L0 -58.8");
    poleOutline.setAttribute("fill", "none");
    poleOutline.setAttribute("stroke", "#70777d");
    poleOutline.setAttribute("stroke-width", "8.4");
    poleOutline.setAttribute("stroke-linecap", "round");
    svg.append(poleOutline);

    const pole = document.createElementNS(svgNamespace, "path");
    pole.setAttribute("d", "M0 0 L0 -58.8");
    pole.setAttribute("fill", "none");
    pole.setAttribute("stroke", "#ffffff");
    pole.setAttribute("stroke-width", "5.46");
    pole.setAttribute("stroke-linecap", "round");
    svg.append(pole);

    const color = kind === "departure" ? "#2477d4" : "#c93636";
    const flag = document.createElementNS(svgNamespace, "path");
    flag.setAttribute(
        "d",
        "M0 -51.24 Q11.76 -54.012 23.52 -51.24 "
        + "Q35.28 -48.468 47.04 -51.24 "
        + "Q43.747 -37.38 47.04 -23.52 "
        + "Q35.28 -20.748 23.52 -23.52 "
        + "Q11.76 -26.292 0 -23.52 Z"
    );
    flag.setAttribute("fill", color);
    flag.setAttribute("stroke", "#3e454b");
    flag.setAttribute("stroke-width", "2.52");
    svg.append(flag);

    const finial = document.createElementNS(svgNamespace, "path");
    finial.setAttribute("d", "M0 -65.1 L6.3 -58.8 L0 -52.5 L-6.3 -58.8 Z");
    finial.setAttribute("fill", "#ffffff");
    finial.setAttribute("stroke", "#70777d");
    finial.setAttribute("stroke-width", "1.05");
    svg.append(finial);

    const text = document.createElementNS(svgNamespace, "text");
    text.setAttribute("x", "23.52");
    text.setAttribute("y", "-37.38");
    text.setAttribute("fill", "#ffffff");
    text.setAttribute("stroke", "rgba(35, 38, 42, 0.85)");
    text.setAttribute("stroke-width", "2.31");
    text.setAttribute("stroke-linejoin", "round");
    text.setAttribute("paint-order", "stroke");
    text.setAttribute("font-family", "Arial, sans-serif");
    text.setAttribute("font-size", "18.06");
    text.setAttribute("font-weight", "bold");
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("dominant-baseline", "central");
    text.textContent = label;
    svg.append(text);

    return svg;
}
