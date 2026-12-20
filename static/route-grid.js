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
import { saveRouteRecord } from "./route-persistence.js";

function getErrorMessage(error) {
    return error
        && typeof error === "object"
        && typeof error.message === "string"
        ? error.message
        : null;
}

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
const intermediateSummary = document.getElementById("route-intermediate-summary");
const resultCost = document.getElementById("route-result-cost");
const totalCost = document.getElementById("route-total-cost");
const resultMessage = document.getElementById("route-result-message");
const plannerStatus = document.getElementById("route-planner-status");
const editStartButton = document.getElementById("route-edit-start");
const editEndButton = document.getElementById("route-edit-end");
const resetRouteButton = document.getElementById("route-reset");
const saveRouteButton = document.getElementById("route-save");
const addIntermediateButton = document.getElementById("route-add-intermediate");
const routeNameInput = document.getElementById("route-name");
const routePlanner = document.querySelector(".route-planner");
const stepCommandesPanel = document.getElementById("route-step-commandes");
const stepCommandesHeading = document.getElementById("route-step-commandes-heading");
const stepCommandesStatus = document.getElementById("route-step-commandes-status");
const stepCommandesList = document.getElementById("route-step-commandes-list");
const stepCommandesSave = document.getElementById("route-step-commandes-save");
const cancelPointButton = document.getElementById("route-cancel-point");
const removeSelectedStepButton = document.getElementById("route-remove-selected-step");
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
        || !(intermediateSummary instanceof HTMLElement)
        || !(resultCost instanceof HTMLElement)
        || !(totalCost instanceof HTMLElement)
        || !(resultMessage instanceof HTMLElement)
        || !(plannerStatus instanceof HTMLElement)
        || !(editStartButton instanceof HTMLButtonElement)
        || !(editEndButton instanceof HTMLButtonElement)
        || !(resetRouteButton instanceof HTMLButtonElement)
        || !(saveRouteButton instanceof HTMLButtonElement)
        || !(addIntermediateButton instanceof HTMLButtonElement)
        || !(routeNameInput instanceof HTMLInputElement)
        || !(routePlanner instanceof HTMLElement)
        || !(stepCommandesPanel instanceof HTMLElement)
        || !(stepCommandesHeading instanceof HTMLElement)
        || !(stepCommandesStatus instanceof HTMLElement)
        || !(stepCommandesList instanceof HTMLElement)
        || !(stepCommandesSave instanceof HTMLButtonElement)
        || !(cancelPointButton instanceof HTMLButtonElement)
        || !(removeSelectedStepButton instanceof HTMLButtonElement)
    ) {
        throw new Error("The route planner controls are missing from the page.");
    }
    removeSelectedStepButton.hidden = true;
    removeSelectedStepButton.disabled = true;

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
        intermediate: [],
        existingMissionId: null,
        existingId: null,
        savedStartId: null,
        savedIntermediateIds: [],
        savedEndId: null,
        temporaryStartKey: null,
        temporaryIntermediateKeys: [],
        temporaryEndKey: null,
        temporaryStepSequence: 0,
        destinations: [],
        mapId: null,
        missionCommands: [],
        selectedStepKey: null,
        selectedStepId: null,
        selectedStepIndex: null,
        selectedIntermediateIndex: null,
        saveOutcomeUnknown: false,
        stepAssociations: new Map(),
        result: null,
        activePoint: "start",
        width: 0,
        height: 0,
        cells: null,
        orientation: null,
        mapCode: null
    };
    const contextualMissionId = Number(routePlanner.dataset.missionId);
    if (Number.isInteger(contextualMissionId) && contextualMissionId > 0) {
        routeState.existingMissionId = contextualMissionId;
        const missionCommandsElement = document.getElementById("route-mission-commandes");
        if (!(missionCommandsElement instanceof HTMLElement)) {
            throw new Error("Les commandes de la mission sont absentes de l’éditeur.");
        }
        const missionCommands = JSON.parse(missionCommandsElement.textContent);
        if (
            !Array.isArray(missionCommands)
            || missionCommands.some((commande) => (
                !commande
                || !Number.isInteger(commande.id)
                || typeof commande.reference !== "string"
                || typeof commande.intitule !== "string"
            ))
        ) {
            throw new Error("Les commandes de la mission sont invalides.");
        }
        routeState.missionCommands = missionCommands;
    }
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
        plannerStatus.dataset.emphasized = "false";
    }

    function setEmphasizedPlannerStatus(message, state) {
        setPlannerStatus(message, state);
        plannerStatus.dataset.emphasized = "true";
    }

    function updateRemoveSelectedStepButton() {
        const hasSelectedIntermediate = (
            routeState.activePoint === null
            && Number.isInteger(routeState.selectedIntermediateIndex)
            && routeState.selectedIntermediateIndex >= 0
            && routeState.selectedIntermediateIndex < routeState.intermediate.length
        );
        removeSelectedStepButton.hidden = !hasSelectedIntermediate;
        removeSelectedStepButton.disabled = !hasSelectedIntermediate;
    }

    function createTemporaryStepKey() {
        routeState.temporaryStepSequence += 1;
        return `temporary-step-${routeState.temporaryStepSequence}`;
    }

    function getStepSqlId(index) {
        if (index === 0) {
            return routeState.savedStartId;
        }
        if (index === routeState.intermediate.length + 1) {
            return routeState.savedEndId;
        }
        return routeState.savedIntermediateIds[index - 1] ?? null;
    }

    function getStepAssociationKey(index) {
        const stepId = getStepSqlId(index);
        if (stepId !== null && stepId !== undefined) {
            return stepId;
        }
        if (index === 0) {
            routeState.temporaryStartKey ??= createTemporaryStepKey();
            return routeState.temporaryStartKey;
        }
        if (index === routeState.intermediate.length + 1) {
            routeState.temporaryEndKey ??= createTemporaryStepKey();
            return routeState.temporaryEndKey;
        }
        const intermediateIndex = index - 1;
        routeState.temporaryIntermediateKeys[intermediateIndex] ??= (
            createTemporaryStepKey()
        );
        return routeState.temporaryIntermediateKeys[intermediateIndex];
    }

    function ensureStepAssociations(stepKey) {
        if (!routeState.stepAssociations.has(stepKey)) {
            routeState.stepAssociations.set(
                stepKey,
                routeState.missionCommands.map((commande) => commande.id)
            );
        }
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

    function drawDestinationMarkers(context, radius, orientation) {
        const grouped = new Map();
        for (const destination of routeState.destinations) {
            if (destination.carte_id !== routeState.mapId) {
                continue;
            }
            const key = `${destination.x};${destination.y}`;
            const existing = grouped.get(key);
            if (existing) {
                existing.count += 1;
            } else {
                grouped.set(key, { x: destination.x, y: destination.y, count: 1 });
            }
        }
        for (const destination of grouped.values()) {
            const center = getHexCellCenter(destination, radius, orientation);
            const size = radius * 0.42;
            context.save();
            context.beginPath();
            context.moveTo(center.x, center.y - size);
            context.lineTo(center.x + size, center.y);
            context.lineTo(center.x, center.y + size);
            context.lineTo(center.x - size, center.y);
            context.closePath();
            context.fillStyle = "#f5b942";
            context.fill();
            context.strokeStyle = "#5d4213";
            context.lineWidth = radius * 0.07;
            context.stroke();
            if (destination.count > 1) {
                context.fillStyle = "#ffffff";
                context.font = `bold ${radius * 0.55}px Arial, sans-serif`;
                context.textAlign = "center";
                context.textBaseline = "middle";
                context.fillText(String(destination.count), center.x, center.y);
            }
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
        routeState.intermediate.forEach((point, index) => {
            drawRouteMarker(
                context,
                point,
                radius,
                String(index + 1),
                "#7b5cd6",
                orientation
            );
        });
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
        const isIntermediate = pointType === "intermediate";
        cancelPointButton.hidden = !isIntermediate;
        updateRemoveSelectedStepButton();
        pointHeading.textContent = isStart
            ? "Choisir le point de départ"
            : isIntermediate
                ? "Ajouter une étape intermédiaire"
                : "Choisir le point d’arrivée";
        pointGuidance.textContent = isStart
            ? "Saisissez les coordonnées ou cliquez sur une case de la carte, puis validez."
            : isIntermediate
                ? "Cliquez sur une case pour l’ajouter immédiatement, ou saisissez les coordonnées puis cliquez sur « Ajouter l’étape »."
                : `Départ sélectionné : ${pointLabel(routeState.start)}. `
                    + "Saisissez l’arrivée ou cliquez sur une case, puis validez.";
        confirmPointButton.textContent = isStart
            ? "Valider le départ"
            : pointType === "intermediate"
                ? "Ajouter l’étape"
                : "Valider l’arrivée";
        returnToStartButton.hidden = isStart || isIntermediate || !routeState.start;
        coordinateX.value = initialPoint ? String(initialPoint.x) : "";
        coordinateY.value = initialPoint ? String(initialPoint.y) : "";
        setPlannerStatus(
            isIntermediate ? "Sélectionnez une case pour la nouvelle étape." : ""
        );
    }

    function showRouteSummary() {
        routeState.activePoint = null;
        cancelPointButton.hidden = true;
        pointPicker.hidden = true;
        routeSummary.hidden = false;
        startSummary.textContent = pointLabel(routeState.start);
        endSummary.textContent = pointLabel(routeState.end);
        intermediateSummary.textContent = routeState.intermediate.length
            ? `Étapes intermédiaires : ${routeState.intermediate.map(pointLabel).join(" → ")}`
            : "Aucune étape intermédiaire.";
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
        updateRemoveSelectedStepButton();
    }

    function calculateRoute() {
        if (!routeState.start || !routeState.end) {
            return;
        }
        const points = [routeState.start, ...routeState.intermediate, routeState.end];
        const segments = [];
        let totalCostValue = 0;
        let totalCells = 0;
        let possible = true;
        for (let index = 0; index < points.length - 1; index += 1) {
            const segment = findOptimalRoute(
                points[index],
                points[index + 1],
                routeState.cells,
                routeState.orientation
            );
            segments.push(segment);
            if (!segment) {
                possible = false;
                break;
            }
            totalCostValue += segment.totalCost;
            totalCells += segment.cells.length - 1;
        }
        routeState.result = possible
            ? {
                totalCost: totalCostValue,
                cells: [{ x: points[0].x, y: points[0].y }].concat(
                    segments.flatMap((segment) => segment.cells.slice(1))
                )
            }
            : null;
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

        if (
            routeState.activePoint === "intermediate"
            && [routeState.start, ...routeState.intermediate, routeState.end]
                .some((existingPoint) => (
                    existingPoint
                    && existingPoint.x === point.x
                    && existingPoint.y === point.y
                ))
        ) {
            setPlannerStatus(
                "Cette case est déjà une étape du trajet. Choisissez une autre case.",
                "error"
            );
            return;
        }

        if (routeState.activePoint === "start") {
            routeState.start = point;
            const stepKey = getStepAssociationKey(0);
            ensureStepAssociations(stepKey);
            if (routeState.end) {
                calculateRoute();
            } else {
                showPointPicker("end");
                grid?.redraw();
            }
            renderStepCommandes(0, stepKey, routeState.savedStartId);
        } else if (routeState.activePoint === "end") {
            routeState.end = point;
            const stepIndex = routeState.intermediate.length + 1;
            const stepKey = getStepAssociationKey(stepIndex);
            ensureStepAssociations(stepKey);
            calculateRoute();
            renderStepCommandes(stepIndex, stepKey, routeState.savedEndId);
        } else if (routeState.activePoint === "intermediate") {
            routeState.intermediate.push(point);
            routeState.savedIntermediateIds.push(null);
            routeState.temporaryIntermediateKeys.push(createTemporaryStepKey());
            routeState.selectedIntermediateIndex = routeState.intermediate.length - 1;
            const stepIndex = routeState.intermediate.length;
            const stepKey = getStepAssociationKey(stepIndex);
            ensureStepAssociations(stepKey);
            cancelPointButton.hidden = true;
            calculateRoute();
            renderStepCommandes(stepIndex, stepKey, null);
            setPlannerStatus(
                `Étape ${routeState.intermediate.length} ajoutée. Le trajet a été recalculé.`,
                "success"
            );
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
        routeState.intermediate = [];
        routeState.savedStartId = null;
        routeState.savedIntermediateIds = [];
        routeState.savedEndId = null;
        routeState.temporaryStartKey = null;
        routeState.temporaryIntermediateKeys = [];
        routeState.temporaryEndKey = null;
        routeState.stepAssociations.clear();
        routeState.selectedStepKey = null;
        routeState.selectedStepId = null;
        routeState.selectedStepIndex = null;
        routeState.selectedIntermediateIndex = null;
        stepCommandesPanel.hidden = true;
        updateRemoveSelectedStepButton();
        routeState.result = null;
        showPointPicker("start");
        grid?.setSelectedCell(null);
        grid?.redraw();
    });
    addIntermediateButton.addEventListener("click", () => {
        routeState.selectedIntermediateIndex = null;
        routeState.selectedStepId = null;
        updateRemoveSelectedStepButton();
        stepCommandesPanel.hidden = true;
        showPointPicker("intermediate");
        grid?.redraw();
    });
    cancelPointButton.addEventListener("click", () => {
        if (routeState.activePoint !== "intermediate") {
            return;
        }
        showRouteSummary();
        setPlannerStatus("Ajout d’étape annulé; le trajet n’a pas été modifié.", "success");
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
                    if (
                        routeState.activePoint !== "intermediate"
                        && characterMovement.handleDestinationClick(cell)
                    ) {
                        return;
                    }
                    api.setSelectedCell(cell, event);
                    if (cell) {
                        const stepPoints = [
                            routeState.start,
                            ...routeState.intermediate,
                            routeState.end
                        ];
                        const stepIndex = stepPoints.findIndex((point) =>
                            point && point.x === cell.x && point.y === cell.y
                        );
                        const intermediateIndex = stepIndex - 1;
                        routeState.selectedIntermediateIndex = (
                            intermediateIndex >= 0
                            && intermediateIndex < routeState.intermediate.length
                        )
                            ? intermediateIndex
                            : null;
                        updateRemoveSelectedStepButton();
                        const stepKey = stepIndex >= 0
                            ? getStepAssociationKey(stepIndex)
                            : null;
                        const stepId = stepIndex >= 0
                            ? getStepSqlId(stepIndex)
                            : null;
                        routeState.selectedStepKey = stepKey;
                        routeState.selectedStepId = stepId;
                        routeState.selectedStepIndex = stepIndex >= 0
                            ? stepIndex
                            : null;
                        if (stepKey !== null) {
                            ensureStepAssociations(stepKey);
                            renderStepCommandes(stepIndex, stepKey, stepId);
                        } else {
                            stepCommandesPanel.hidden = true;
                        }
                    } else {
                        routeState.selectedIntermediateIndex = null;
                        updateRemoveSelectedStepButton();
                        stepCommandesPanel.hidden = true;
                    }
                    if (!cell || !routeState.activePoint) {
                        return;
                    }
                    coordinateX.value = String(cell.x);
                    coordinateY.value = String(cell.y);
                    if (routeState.activePoint === "intermediate") {
                        confirmPoint();
                    } else {
                        setPlannerStatus(
                            `Case ${pointLabel(cell)} sélectionnée; confirmez ce point.`
                        );
                    }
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
                drawDestinationMarkers(context, radius, orientation);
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

    let existingTrajetLoaded = false;

    function initializeTrajetMetadata(trajet) {
        routeState.existingId = trajet.id;
        routeState.existingMissionId = trajet.mission_id;
        routeNameInput.value = trajet.nom || "";
        routeState.destinations = Array.isArray(trajet.destinations)
            ? trajet.destinations
            : [];
        routeState.missionCommands = Array.isArray(trajet.commandes_mission)
            ? trajet.commandes_mission
            : [];
        routeState.stepAssociations = new Map(
            trajet.etapes.map((step) => [
                step.id,
                Array.isArray(step.commandes)
                    ? step.commandes.map((commande) => commande.id)
                    : []
            ])
        );
    }

    async function loadExistingTrajet() {
        if (existingTrajetLoaded) {
            return;
        }
        existingTrajetLoaded = true;
        const trajetId = routePlanner.dataset.trajetId;
        if (!trajetId) {
            return;
        }
        const response = await fetch(`/api/trajets/${encodeURIComponent(trajetId)}`, {
            credentials: "same-origin",
            headers: { Accept: "application/json" }
        });
        if (!response.ok) {
            throw new Error(`Impossible de charger le trajet (HTTP ${response.status}).`);
        }
        const trajet = await response.json();
        if (
            !trajet
            || !Number.isInteger(trajet.id)
            || !Array.isArray(trajet.etapes)
        ) {
            throw new Error("Le serveur a renvoyé un trajet incomplet ou invalide.");
        }
        initializeTrajetMetadata(trajet);
        if (!Array.isArray(trajet.etapes) || trajet.etapes.length === 0) {
            grid?.redraw();
            return;
        }
        const firstStep = trajet.etapes[0];
        if (routeState.mapCode !== firstStep.carte_code) {
            mapSelector.value = firstStep.carte_code;
            existingTrajetLoaded = false;
            await loadMap(firstStep.carte_code);
            return;
        }
        routeState.savedStartId = trajet.etapes[0].id;
        routeState.savedEndId = trajet.etapes[trajet.etapes.length - 1].id;
        routeState.savedIntermediateIds = trajet.etapes
            .slice(1, -1)
            .map((step) => step.id);
        routeState.temporaryStartKey = null;
        routeState.temporaryIntermediateKeys = [];
        routeState.temporaryEndKey = null;
        routeState.start = { x: trajet.etapes[0].x, y: trajet.etapes[0].y };
        routeState.end = {
            x: trajet.etapes[trajet.etapes.length - 1].x,
            y: trajet.etapes[trajet.etapes.length - 1].y
        };
        routeState.intermediate = trajet.etapes.slice(1, -1).map((step) => ({
            x: step.x,
            y: step.y
        }));
        calculateRoute();
    }

    function renderStepCommandes(stepIndex, stepKey, stepId) {
        routeState.selectedStepKey = stepKey;
        routeState.selectedStepId = stepId;
        routeState.selectedStepIndex = stepIndex;
        if (routeState.existingMissionId === null) {
            stepCommandesPanel.hidden = true;
            return;
        }
        stepCommandesPanel.hidden = false;
        const lastStepIndex = routeState.intermediate.length + 1;
        stepCommandesHeading.textContent = stepIndex === 0
            ? "Commandes au départ"
            : stepIndex === lastStepIndex
                ? "Commandes à l’arrivée"
                : `Commandes de l’étape ${stepIndex}`;
        stepCommandesList.replaceChildren();
        stepCommandesSave.hidden = !Number.isInteger(stepId);
        if (routeState.missionCommands.length === 0) {
            stepCommandesStatus.textContent = "Cette mission ne comporte aucune commande.";
            return;
        }
        ensureStepAssociations(stepKey);
        stepCommandesStatus.textContent = Number.isInteger(stepId)
            ? "Cochez les commandes puis enregistrez les associations ou le trajet."
            : "Vos choix seront appliqués lors de l’enregistrement du trajet.";
        const associated = new Set(routeState.stepAssociations.get(stepKey) || []);
        for (const commande of routeState.missionCommands) {
            const label = document.createElement("label");
            label.className = "route-step-command";
            const checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.value = String(commande.id);
            checkbox.checked = associated.has(commande.id);
            const details = document.createElement("span");
            details.className = "route-step-command__details";
            const reference = document.createElement("strong");
            reference.className = "route-step-command__reference";
            reference.textContent = commande.reference;
            const title = document.createElement("span");
            title.className = "route-step-command__title";
            title.textContent = commande.intitule;
            details.append(reference, title);
            label.append(checkbox, details);
            checkbox.addEventListener("change", () => {
                const ids = Array.from(
                    stepCommandesList.querySelectorAll(
                        "input[type='checkbox']:checked"
                    )
                ).map((item) => Number(item.value));
                routeState.stepAssociations.set(stepKey, ids);
                stepCommandesStatus.textContent = Number.isInteger(stepId)
                    ? "Choix modifiés. Enregistrez les associations ou le trajet."
                    : "Choix mémorisés; ils seront appliqués lors de l’enregistrement du trajet.";
            });
            stepCommandesList.append(label);
        }
    }

    function removeSelectedIntermediateStep() {
        const index = routeState.selectedIntermediateIndex;
        if (index === null || index < 0 || index >= routeState.intermediate.length) {
            setPlannerStatus("Sélectionnez une étape intermédiaire avant de la supprimer.", "error");
            return;
        }
        const stepId = routeState.savedIntermediateIds[index];
        const stepKey = stepId ?? routeState.temporaryIntermediateKeys[index];
        routeState.intermediate.splice(index, 1);
        routeState.savedIntermediateIds.splice(index, 1);
        routeState.temporaryIntermediateKeys.splice(index, 1);
        routeState.stepAssociations.delete(stepKey);
        routeState.selectedIntermediateIndex = null;
        updateRemoveSelectedStepButton();
        routeState.selectedStepKey = null;
        routeState.selectedStepId = null;
        routeState.selectedStepIndex = null;
        stepCommandesPanel.hidden = true;
        calculateRoute();
        setPlannerStatus("Étape supprimée. Le trajet a été recalculé.", "success");
    }

    stepCommandesSave.addEventListener("click", async () => {
        const stepId = routeState.selectedStepId;
        if (!stepId) {
            return;
        }
        const ids = Array.from(
            stepCommandesList.querySelectorAll("input[type='checkbox']:checked")
        ).map((checkbox) => Number(checkbox.value));
        stepCommandesSave.disabled = true;
        stepCommandesStatus.textContent = "Enregistrement des associations…";
        try {
            const response = await fetch(
                `/api/trajets/${routeState.existingId}/etapes/${stepId}/commandes`,
                {
                    method: "PUT",
                    credentials: "same-origin",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ commande_ids: ids })
                }
            );
            if (!response.ok) {
                let detail = `Erreur HTTP ${response.status}.`;
                try {
                    const body = await response.json();
                    if (typeof body.detail === "string") {
                        detail = body.detail;
                    }
                } catch {
                    // Keep the HTTP status when the server does not return JSON.
                }
                throw new Error(detail);
            }
            routeState.stepAssociations.set(stepId, ids);
            if (routeState.selectedStepId === stepId) {
                stepCommandesStatus.textContent = "Associations enregistrées.";
            }
        } catch (error) {
            if (routeState.selectedStepId === stepId) {
                const detail = getErrorMessage(error);
                stepCommandesStatus.textContent = detail
                    ? `Échec de l’enregistrement : ${detail}`
                    : "Échec inattendu de l’enregistrement des associations.";
            }
        } finally {
            stepCommandesSave.disabled = false;
        }
    });

    removeSelectedStepButton.addEventListener("click", removeSelectedIntermediateStep);

    let isSavingRoute = false;

    function setSavedRouteId(routeId) {
        routeState.existingId = routeId;
        routePlanner.dataset.trajetId = String(routeId);
        const url = new URL(window.location.href);
        url.searchParams.set("trajet_id", String(routeId));
        window.history.replaceState(null, "", url);
    }

    saveRouteButton.addEventListener("click", async () => {
        if (!routeState.start || !routeState.end) {
            setPlannerStatus("Sélectionnez le départ et l’arrivée avant d’enregistrer.", "error");
            return;
        }
        if (routeState.saveOutcomeUnknown) {
            setPlannerStatus(
                "Le résultat d’un enregistrement précédent est incertain. Vérifiez /trajets puis rouvrez le trajet avant de réessayer.",
                "error"
            );
            return;
        }
        if (isSavingRoute) {
            return;
        }

        isSavingRoute = true;
        saveRouteButton.disabled = true;
        const originalButtonText = saveRouteButton.textContent;
        saveRouteButton.textContent = "Enregistrement…";
        setEmphasizedPlannerStatus("Enregistrement en cours...", "pending");

        const points = [routeState.start, ...routeState.intermediate, routeState.end];
        const stepIds = [
            routeState.savedStartId,
            ...routeState.savedIntermediateIds,
            routeState.savedEndId
        ];
        const associationKeys = points.map((_, index) => {
            const key = getStepAssociationKey(index);
            ensureStepAssociations(key);
            return key;
        });
        const payload = {
            nom: routeNameInput.value,
            mission_id: routeState.existingMissionId,
            etapes: points.map((point, position) => {
                const step = {
                    id: stepIds[position] ?? null,
                    x: point.x,
                    y: point.y
                };
                if (routeState.existingMissionId !== null) {
                    step.commandes = routeState.stepAssociations.get(
                        associationKeys[position]
                    );
                }
                return step;
            })
        };
        try {
            const { saved, orderedSteps } = await saveRouteRecord({
                fetcher: window.fetch.bind(window),
                mapCode: routeState.mapCode,
                existingId: routeState.existingId,
                payload
            });
            setSavedRouteId(saved.id);
            routeState.savedStartId = orderedSteps[0].id;
            routeState.savedEndId = orderedSteps[orderedSteps.length - 1].id;
            routeState.savedIntermediateIds = orderedSteps
                .slice(1, -1)
                .map((step) => step.id);

            orderedSteps.forEach((step, index) => {
                const previousKey = associationKeys[index];
                const associations = routeState.stepAssociations.get(previousKey) || [];
                routeState.stepAssociations.set(step.id, associations);
                if (previousKey !== step.id) {
                    routeState.stepAssociations.delete(previousKey);
                }
            });
            routeState.temporaryStartKey = null;
            routeState.temporaryIntermediateKeys = [];
            routeState.temporaryEndKey = null;
            if (routeState.selectedStepIndex !== null) {
                const selectedStep = orderedSteps[routeState.selectedStepIndex];
                renderStepCommandes(
                    routeState.selectedStepIndex,
                    selectedStep.id,
                    selectedStep.id
                );
            }
            setEmphasizedPlannerStatus(
                `${routeNameInput.value.trim() || `Trajet ${saved.id}`} enregistré.`,
                "success"
            );
        } catch (error) {
            if (Number.isInteger(error.routeId) && error.routeId > 0) {
                setSavedRouteId(error.routeId);
                routeState.saveOutcomeUnknown = true;
                saveRouteButton.disabled = true;
                setPlannerStatus(
                    `La confirmation du trajet ${error.routeId} est incomplète. Rouvrez-le depuis /trajets avant toute nouvelle sauvegarde.`,
                    "error"
                );
            } else if (error.outcomeUnknown) {
                routeState.saveOutcomeUnknown = true;
                saveRouteButton.disabled = true;
                setPlannerStatus(
                    "La connexion a été interrompue et le serveur a peut-être enregistré le trajet. Vérifiez /trajets avant de réessayer.",
                    "error"
                );
            } else {
                setPlannerStatus(
                    getErrorMessage(error) || "Erreur inattendue pendant l’enregistrement.",
                    "error"
                );
            }
        } finally {
            isSavingRoute = false;
            saveRouteButton.textContent = originalButtonText;
            if (!routeState.saveOutcomeUnknown) {
                saveRouteButton.disabled = false;
            }
        }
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
                mapCode: code,
                mapId: mapData.id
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
            await loadExistingTrajet();
        } catch (error) {
            mapSelector.value = previousMapCode ?? code;
            confirmPointButton.disabled = !grid;
            const detail = getErrorMessage(error) || "Erreur inconnue.";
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
