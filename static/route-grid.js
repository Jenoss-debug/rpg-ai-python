import {
    createHexGrid,
    drawDesertTexture,
    drawForestTrees,
    getHexCellCenter,
    getMapOrientation,
    drawMountain,
    drawRoadNetwork,
    drawPlainMarks,
    drawSnowTexture,
    traceHexagonPath
} from "./hex-grid.js";
import { createSelectedCellPanel } from "./selected-cell-panel.js";
import { findOptimalRoute } from "./route-finder.js";
import { createCharacterLayer } from "./character-layer.js";
import {
    getTerrainByCode,
    getTerrainVariants,
    TERRAIN_CATALOG
} from "./terrain-catalog.js";
import { createCharacterMovement } from "./character-movement.js";

const canvas = document.getElementById("route-grid");
const coordinatesToggle = document.getElementById("show-coordinates");
const movementPanel = document.getElementById("character-movement-panel");
const mapSelector = document.getElementById("route-map-selector");
const overlays = document.querySelector(".canvas-overlays");
const loadStatus = document.getElementById("route-map-load-status");
const routeControls = document.getElementById("route-planner-controls");
const pointPicker = document.getElementById("route-point-picker");
const pointHeading = document.getElementById("route-planner-heading");
const pointGuidance = document.getElementById("route-point-guidance");
const coordinateX = document.getElementById("route-coordinate-x");
const coordinateY = document.getElementById("route-coordinate-y");
const confirmPointButton = document.getElementById("route-point-confirm");
const returnToStartButton = document.getElementById("route-return-to-start");
const routeSummary = document.getElementById("route-summary");
const startSummary = document.getElementById("route-start-summary");
const endSummary = document.getElementById("route-end-summary");
const resultCost = document.getElementById("route-result-cost");
const totalCost = document.getElementById("route-total-cost");
const resultMessage = document.getElementById("route-result-message");
const plannerStatus = document.getElementById("route-planner-status");
const editStartButton = document.getElementById("route-edit-start");
const editEndButton = document.getElementById("route-edit-end");
const resetRouteButton = document.getElementById("route-reset");
if (canvas instanceof HTMLCanvasElement) {
    if (
        !(mapSelector instanceof HTMLSelectElement)
        || !(movementPanel instanceof HTMLElement)
        || !(loadStatus instanceof HTMLElement)
        || !(routeControls instanceof HTMLElement)
        || !(pointPicker instanceof HTMLElement)
        || !(pointHeading instanceof HTMLElement)
        || !(pointGuidance instanceof HTMLElement)
        || !(coordinateX instanceof HTMLInputElement)
        || !(coordinateY instanceof HTMLInputElement)
        || !(confirmPointButton instanceof HTMLButtonElement)
        || !(returnToStartButton instanceof HTMLButtonElement)
        || !(routeSummary instanceof HTMLElement)
        || !(startSummary instanceof HTMLElement)
        || !(endSummary instanceof HTMLElement)
        || !(resultCost instanceof HTMLElement)
        || !(totalCost instanceof HTMLElement)
        || !(resultMessage instanceof HTMLElement)
        || !(plannerStatus instanceof HTMLElement)
        || !(editStartButton instanceof HTMLButtonElement)
        || !(editEndButton instanceof HTMLButtonElement)
        || !(resetRouteButton instanceof HTMLButtonElement)
    ) {
        throw new Error("The route planner controls are missing from the page.");
    }

    const updateSelectedCellPanel = createSelectedCellPanel(
        document.querySelector(".map-cell-details")
    );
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
    const routeState = {
        start: null,
        end: null,
        result: null,
        activePoint: "start",
        width: 0,
        height: 0,
        cells: null,
        orientation: null,
        mapCode: null
    };
    let grid;
    let charactersByCell = new Map();
    const characterLayer = createCharacterLayer();
    characterLayer.setRedraw(() => grid?.redraw());

    function pointLabel(point) {
        return `(${point.x}, ${point.y})`;
    }

    function setPlannerStatus(message, state = "") {
        plannerStatus.textContent = message;
        plannerStatus.dataset.state = state;
    }

    function drawRouteMarker(
        context,
        point,
        radius,
        label,
        color,
        orientation
    ) {
        if (!point) {
            return;
        }

        const center = getHexCellCenter(point, radius, orientation);
        const poleX = center.x;
        const poleTop = center.y - radius * 1.4;
        const poleBottom = center.y;
        const flagWidth = radius * 1.12;
        const flagHeight = radius * 0.66;
        const flagTop = poleTop + radius * 0.18;
        const finialSize = radius * 0.15;
        const waveHeight = flagHeight * 0.1;
        const flagEdge = (progress) => poleX + flagWidth * progress;
        context.save();
        context.lineCap = "round";
        context.lineJoin = "round";

        context.beginPath();
        context.moveTo(poleX, poleBottom);
        context.lineTo(poleX, poleTop);
        context.strokeStyle = "#70777d";
        context.lineWidth = radius * 0.2;
        context.stroke();
        context.strokeStyle = "#ffffff";
        context.lineWidth = radius * 0.13;
        context.stroke();

        context.beginPath();
        context.moveTo(poleX, flagTop);
        context.quadraticCurveTo(
            flagEdge(0.25),
            flagTop - waveHeight,
            flagEdge(0.5),
            flagTop
        );
        context.quadraticCurveTo(
            flagEdge(0.75),
            flagTop + waveHeight,
            flagEdge(1),
            flagTop
        );
        context.quadraticCurveTo(
            flagEdge(0.93),
            flagTop + flagHeight * 0.5,
            flagEdge(1),
            flagTop + flagHeight
        );
        context.quadraticCurveTo(
            flagEdge(0.75),
            flagTop + flagHeight + waveHeight,
            flagEdge(0.5),
            flagTop + flagHeight
        );
        context.quadraticCurveTo(
            flagEdge(0.25),
            flagTop + flagHeight - waveHeight,
            poleX,
            flagTop + flagHeight
        );
        context.closePath();
        context.fillStyle = color;
        context.fill();
        context.strokeStyle = "#3e454b";
        context.lineWidth = radius * 0.06;
        context.stroke();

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
        const labelX = poleX + flagWidth / 2;
        context.strokeText(label, labelX, flagTop + flagHeight / 2);
        context.fillText(label, labelX, flagTop + flagHeight / 2);
        context.restore();
    }

    function drawEndpointBorder(context, geometry, color) {
        const { radius } = geometry;
        const innerRadius = radius * 0.88;
        const innerGeometry = {
            ...geometry,
            radius: innerRadius,
            width: geometry.width * 0.88,
            height: geometry.height * 0.88
        };
        context.save();
        traceHexagonPath(context, innerGeometry);
        context.strokeStyle = color;
        context.lineWidth = radius * 0.085;
        context.stroke();
        context.restore();
    }

    function drawCalculatedRoutePath(context, radius, orientation) {
        const route = routeState.result;
        if (route && route.cells.length > 1) {
            context.save();
            context.beginPath();
            route.cells.forEach((cell, index) => {
                const center = getHexCellCenter(cell, radius, orientation);
                if (index === 0) {
                    context.moveTo(center.x, center.y);
                } else {
                    context.lineTo(center.x, center.y);
                }
            });
            context.lineCap = "round";
            context.lineJoin = "round";
            context.strokeStyle = "#11161e";
            context.lineWidth = radius * 0.3;
            context.stroke();
            context.strokeStyle = "#41d66f";
            context.lineWidth = radius * 0.19;
            context.stroke();
            context.restore();
        }
    }

    function drawRouteMarkers(context, radius, orientation) {
        drawRouteMarker(
            context,
            routeState.start,
            radius,
            "D",
            "#2477d4",
            orientation
        );
        drawRouteMarker(
            context,
            routeState.end,
            radius,
            "A",
            "#c93636",
            orientation
        );
    }

    function showPointPicker(pointType, initialPoint = null) {
        routeState.activePoint = pointType;
        pointPicker.hidden = false;
        routeSummary.hidden = true;
        resultMessage.textContent = "";
        resultCost.hidden = true;
        const isStart = pointType === "start";
        pointHeading.textContent = isStart
            ? "Choisir le point de départ"
            : "Choisir le point d’arrivée";
        pointGuidance.textContent = isStart
            ? "Saisissez les coordonnées ou cliquez sur une case de la carte, puis validez."
            : `Départ sélectionné : ${pointLabel(routeState.start)}. `
                + "Saisissez l’arrivée ou cliquez sur une case, puis validez.";
        confirmPointButton.textContent = isStart
            ? "Valider le départ"
            : "Valider l’arrivée";
        returnToStartButton.hidden = isStart || !routeState.start;
        coordinateX.value = initialPoint ? String(initialPoint.x) : "";
        coordinateY.value = initialPoint ? String(initialPoint.y) : "";
        setPlannerStatus("");
    }

    function showRouteSummary() {
        routeState.activePoint = null;
        pointPicker.hidden = true;
        routeSummary.hidden = false;
        startSummary.textContent = pointLabel(routeState.start);
        endSummary.textContent = pointLabel(routeState.end);
        if (routeState.result) {
            totalCost.textContent = (
                `${routeState.result.totalCost.toLocaleString("fr-FR")} PM`
            );
            resultCost.hidden = false;
            const traversedCells = routeState.result.cells.length - 1;
            resultMessage.textContent = (
                `${traversedCells} case${traversedCells === 1 ? "" : "s"} `
                + `traversée${traversedCells === 1 ? "" : "s"}.`
            );
            resultMessage.dataset.state = "success";
        } else {
            resultCost.hidden = true;
            resultMessage.textContent = (
                "Aucun chemin praticable ne relie ces deux points."
            );
            resultMessage.dataset.state = "error";
        }
        setPlannerStatus("");
    }

    function calculateRoute() {
        routeState.result = findOptimalRoute(
            routeState.start,
            routeState.end,
            routeState.cells,
            routeState.orientation
        );
        showRouteSummary();
        grid?.redraw();
    }

    function confirmPoint() {
        const x = coordinateX.valueAsNumber;
        const y = coordinateY.valueAsNumber;
        if (
            !Number.isInteger(x)
            || !Number.isInteger(y)
            || x < 0
            || x >= routeState.width
            || y < 0
            || y >= routeState.height
        ) {
            setPlannerStatus(
                `Coordonnées invalides. X doit être compris entre 0 et `
                + `${routeState.width - 1} et Y entre 0 et ${routeState.height - 1}.`,
                "error"
            );
            return;
        }

        const point = { x, y };
        if (!routeState.cells.has(`${x};${y}`)) {
            setPlannerStatus(
                "Cette case n’existe pas sur la carte.",
                "error"
            );
            return;
        }

        if (routeState.activePoint === "start") {
            routeState.start = point;
            if (routeState.end) {
                calculateRoute();
            } else {
                showPointPicker("end");
                grid?.redraw();
            }
        } else {
            routeState.end = point;
            calculateRoute();
        }
    }

    coordinateX.addEventListener("input", () => {
        setPlannerStatus("");
    });
    coordinateY.addEventListener("input", () => {
        setPlannerStatus("");
    });
    confirmPointButton.addEventListener("click", confirmPoint);
    returnToStartButton.addEventListener("click", () => {
        routeState.result = null;
        showPointPicker("start", routeState.start);
        grid?.redraw();
    });
    editStartButton.addEventListener("click", () => {
        routeState.result = null;
        showPointPicker("start", routeState.start);
        grid?.redraw();
    });
    editEndButton.addEventListener("click", () => {
        routeState.result = null;
        showPointPicker("end", routeState.end);
        grid?.redraw();
    });
    resetRouteButton.addEventListener("click", () => {
        routeState.start = null;
        routeState.end = null;
        routeState.result = null;
        showPointPicker("start");
        grid?.setSelectedCell(null);
        grid?.redraw();
    });

    function decodeMapData(data, expectedCode) {
        if (
            !data
            || data.code !== expectedCode
            || !Number.isInteger(data.largeur)
            || data.largeur < 1
            || !Number.isInteger(data.hauteur)
            || data.hauteur < 1
            || !Array.isArray(data.cases)
        ) {
            throw new Error("Les informations reçues pour la carte sont invalides.");
        }

        const paintedCells = new Map();
        for (const cell of data.cases) {
            if (
                !cell
                || !Number.isInteger(cell.x)
                || !Number.isInteger(cell.y)
                || cell.x < 0
                || cell.x >= data.largeur
                || cell.y < 0
                || cell.y >= data.hauteur
            ) {
                throw new Error("La carte contient des coordonnées invalides.");
            }

            const variants = variantColors.get(cell.terrain_code);
            if (!variants?.has(cell.variant)) {
                throw new Error(
                    "La carte contient un terrain ou une variante inconnue."
                );
            }

            const key = `${cell.x};${cell.y}`;
            if (paintedCells.has(key)) {
                throw new Error("La carte contient des coordonnées dupliquées.");
            }
            paintedCells.set(key, {
                terrainCode: cell.terrain_code,
                variant: cell.variant
            });
        }
        return paintedCells;
    }

    function decodeCharacterData(data, mapData) {
        if (!data || !Array.isArray(data.personnages)) {
            throw new Error("Les informations des personnages sont invalides.");
        }

        const byCell = new Map();
        for (const personnage of data.personnages) {
            if (
                !personnage
                || !Number.isInteger(personnage.id)
                || typeof personnage.nom !== "string"
                || typeof personnage.matricule !== "string"
                || !Number.isInteger(personnage.x)
                || personnage.x < 0
                || personnage.x >= mapData.largeur
                || !Number.isInteger(personnage.y)
                || personnage.y < 0
                || personnage.y >= mapData.hauteur
            ) {
                throw new Error("La carte contient un personnage invalide.");
            }

            const key = `${personnage.x};${personnage.y}`;
            if (byCell.has(key)) {
                throw new Error(
                    "Plusieurs personnages occupent la même case de cette carte."
                );
            }
            byCell.set(key, personnage);
        }
        return byCell;
    }

    function createRouteGrid(mapData, paintedCells, orientation) {
        function getCellDetails(cell) {
            if (!cell) {
                return null;
            }

            const paint = paintedCells.get(`${cell.x};${cell.y}`);
            const terrain = paint
                ? getTerrainByCode(paint.terrainCode)
                : null;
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

        return createHexGrid(canvas, {
            columns: mapData.largeur,
            rows: mapData.hauteur,
            orientation,
            hexRadius: 42,
            minZoom: 0.1,
            maxZoom: 3,
            recenterStartZoom: 0.6,
            coordinateZoomThreshold: 0.75,
            interactionBlockers: overlays ? [overlays] : [],
            showCoordinates: coordinatesToggle?.checked ?? false,
            interactionMode: {
                onCellClick(cell, event, api) {
                    if (characterMovement.handleDestinationClick(cell)) {
                        return;
                    }
                    api.setSelectedCell(cell, event);
                    if (!cell || !routeState.activePoint) {
                        return;
                    }
                    coordinateX.value = String(cell.x);
                    coordinateY.value = String(cell.y);
                    setPlannerStatus(
                        `Case ${pointLabel(cell)} sélectionnée; confirmez ce point.`
                    );
                }
            },
            onCellRender(context, cell) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) {
                    return;
                }

                const backgroundColor = variantColors.get(
                    paint.terrainCode
                ).get(paint.variant);
                context.fillStyle = backgroundColor;
                context.fill();
            },
            onCellDecoration(context, cell, geometry) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) {
                    return;
                }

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
                hexRadius: radius,
                orientation: overlayOrientation,
                zoom,
                minZoom,
                maxZoom,
                recenterStartZoom
            }) {
                drawRoadNetwork(
                    context,
                    paintedCells,
                    radius,
                    orientation
                );
                drawCalculatedRoutePath(context, radius, orientation);
                characterLayer.draw(context, {
                    hexRadius: radius,
                    orientation: overlayOrientation,
                    zoom,
                    minZoom,
                    maxZoom,
                    recenterStartZoom
                });
                drawRouteMarkers(context, radius, orientation);
            },
            onCellOverlay(context, cell, geometry) {
                const paint = paintedCells.get(`${cell.x};${cell.y}`);
                if (!paint) {
                    return;
                }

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
            onCellBorder(context, cell, geometry) {
                if (
                    routeState.start
                    && cell.x === routeState.start.x
                    && cell.y === routeState.start.y
                ) {
                    drawEndpointBorder(context, geometry, "#2477d4");
                }
                if (
                    routeState.end
                    && cell.x === routeState.end.x
                    && cell.y === routeState.end.y
                ) {
                    drawEndpointBorder(context, geometry, "#c93636");
                }
            },
            onSelectionChange(cell) {
                const details = getCellDetails(cell);
                characterMovement.setSelectedCharacter(details?.occupant);
                updateSelectedCellPanel(cell, details);
            }
        });
    }

    function updateCharacterAfterMovement(character, previousCharacter) {
        charactersByCell.delete(`${previousCharacter.x};${previousCharacter.y}`);
        if (character.plan === routeState.mapCode) {
            charactersByCell.set(`${character.x};${character.y}`, character);
        }
        characterLayer.setPersonnages(Array.from(charactersByCell.values()));

        if (character.plan === routeState.mapCode) {
            grid?.setSelectedCell({ x: character.x, y: character.y });
        } else {
            grid?.setSelectedCell(null);
            characterMovement.setSelectedCharacter(null);
            grid?.redraw();
        }
    }

    const characterMovement = createCharacterMovement(movementPanel, {
        getCurrentMapCode: () => routeState.mapCode,
        getCharactersByCell: () => charactersByCell,
        onCharacterMoved: updateCharacterAfterMovement
    });

    async function loadMap(code) {
        const previousMapCode = routeState.mapCode;
        const selectedOption = mapSelector.selectedOptions[0];
        loadStatus.textContent = `Chargement de ${selectedOption?.textContent ?? "la carte"}…`;
        loadStatus.dataset.state = "pending";
        mapSelector.disabled = true;
        confirmPointButton.disabled = true;

        try {
            const response = await fetch(
                `/api/admin/cartes/${encodeURIComponent(code)}`,
                {
                    credentials: "same-origin",
                    headers: { Accept: "application/json" }
                }
            );
            if (!response.ok) {
                throw new Error(`Erreur HTTP ${response.status}.`);
            }

            const mapData = await response.json();
            const paintedCells = decodeMapData(mapData, code);
            const characterResponse = await fetch(
                `/api/cartes/${encodeURIComponent(code)}/personnages`,
                {
                    credentials: "same-origin",
                    headers: { Accept: "application/json" }
                }
            );
            if (!characterResponse.ok) {
                throw new Error(`Erreur personnages HTTP ${characterResponse.status}.`);
            }
            const characterData = await characterResponse.json();
            const nextCharactersByCell = decodeCharacterData(
                characterData,
                mapData
            );
            const orientation = getMapOrientation(code);
            const previousState = {
                start: routeState.start,
                end: routeState.end,
                result: routeState.result,
                activePoint: routeState.activePoint,
                width: routeState.width,
                height: routeState.height,
                cells: routeState.cells,
                orientation: routeState.orientation,
                mapCode: routeState.mapCode
            };
            Object.assign(routeState, {
                start: null,
                end: null,
                result: null,
                activePoint: "start",
                width: mapData.largeur,
                height: mapData.hauteur,
                cells: paintedCells,
                orientation,
                mapCode: code
            });

            const previousCharactersByCell = charactersByCell;
            let nextGrid;
            try {
                charactersByCell = nextCharactersByCell;
                characterLayer.setPersonnages(
                    Array.from(charactersByCell.values())
                );
                nextGrid = createRouteGrid(mapData, paintedCells, orientation);
            } catch (error) {
                Object.assign(routeState, previousState);
                charactersByCell = previousCharactersByCell;
                characterLayer.setPersonnages(
                    Array.from(previousCharactersByCell.values())
                );
                throw error;
            }
            grid?.dispose();
            grid = nextGrid;
            coordinateX.max = String(mapData.largeur - 1);
            coordinateY.max = String(mapData.hauteur - 1);
            mapSelector.value = code;
            characterMovement.setSelectedCharacter(null);
            updateSelectedCellPanel(null, null);
            confirmPointButton.disabled = false;
            showPointPicker("start");
            canvas.setAttribute(
                "aria-label",
                `Carte ${mapData.nom}, quadrillage hexagonal de `
                + `${mapData.largeur} colonnes et ${mapData.hauteur} lignes`
            );
            loadStatus.textContent = `${mapData.nom} chargée.`;
            loadStatus.dataset.state = "success";
        } catch (error) {
            mapSelector.value = previousMapCode ?? code;
            confirmPointButton.disabled = !grid;
            const detail = error instanceof Error
                ? error.message
                : "Erreur inconnue.";
            loadStatus.textContent = (
                `Impossible de charger la carte : ${detail}`
            );
            loadStatus.dataset.state = "error";
        } finally {
            mapSelector.disabled = false;
        }
    }

    coordinatesToggle?.addEventListener("change", () => {
        grid?.setCoordinatesVisible(coordinatesToggle.checked);
    });
    mapSelector.addEventListener("change", () => {
        loadMap(mapSelector.value);
    });
    loadMap(mapSelector.value);
}
