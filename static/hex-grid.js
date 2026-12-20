/**
 * Pages can customize gestures and pass overlay elements as interaction blockers.
 */
const INITIAL_ZOOM = 0.45;
export const HEX_GRID_ORIENTATION = Object.freeze({
    FLAT: "flat",
    POINTY: "pointy"
});
const MAP_ORIENTATIONS = Object.freeze({
    terres_neutres: HEX_GRID_ORIENTATION.FLAT,
    enfer: HEX_GRID_ORIENTATION.POINTY,
    paradis: HEX_GRID_ORIENTATION.POINTY,
    limbes: HEX_GRID_ORIENTATION.POINTY
});
const DESERT_TEXTURE_SPOTS = [
    [13, 12, 7, "light"],
    [28, 10, 5, "dark"],
    [46, 14, 8, "dark"],
    [18, 27, 8, "dark"],
    [38, 29, 6, "light"],
    [52, 33, 7, "dark"],
    [12, 43, 6, "light"],
    [29, 47, 8, "dark"],
    [47, 49, 7, "light"],
    [20, 57, 5, "dark"],
    [39, 57, 6, "light"]
];
const SNOW_CROSS_OFFSETS = Object.freeze({
    1: [-0.12, -0.1],
    2: [0.12, -0.08],
    3: [-0.06, 0.13],
    4: [0.13, 0.1]
});
const desertTextureCanvases = new Map();
const desertPatternCache = new WeakMap();
const FOREST_TREE_LAYOUTS = Object.freeze({
    forest: Object.freeze({
        1: [
            [-0.17, -0.16, 0.74, 0.82],
            [0.17, -0.17, 0.92, 0.72],
            [-0.04, 0.34, 0.82, 0.96]
        ],
        2: [
            [-0.38, -0.27, 0.78, 0.9],
            [0.38, -0.2, 0.96, 0.78],
            [0, 0.42, 0.84, 0.96]
        ],
        3: [
            [-0.08, -0.01, 0.88, 0.92],
            [0.08, 0.01, 0.88, 0.76],
            [0.47, 0.18, 0.76, 0.98]
        ],
        4: [
            [-0.08, -0.04, 1, 1],
            [0.24, -0.12, 0.7, 0.76],
            [-0.52, -0.02, 0.64, 0.88]
        ]
    }),
    deep_forest: Object.freeze({
        1: [
            [-0.42, 0, 0.6, 0.6],
            [-0.28, -0.24, 0.42, 0.42],
            [-0.22, 0.25, 0.4, 0.4],
            [0, -0.32, 0.87, 0.87],
            [-0.02, 0.1, 0.49, 0.49]
        ],
        2: [
            [-0.52, -0.04, 0.62, 0.62],
            [-0.35, 0.01, 0.84, 0.84],
            [-0.05, -0.1, 0.6, 0.6],
            [-0.05, 0.2, 0.55, 0.55],
            [0.3, -0.38, 0.9, 0.9]
        ],
        3: [
            [-0.22, -0.34, 0.82, 0.82],
            [-0.31, -0.27, 0.43, 0.43],
            [0.13, -0.34, 0.8, 0.8],
            [-0.15, 0.18, 0.43, 0.43],
            [0.16, 0.38, 0.84, 0.84]
        ],
        4: [
            [-0.43, -0.16, 0.82, 0.82],
            [-0.32, 0.04, 0.84, 0.84],
            [-0.47, 0, 0.6, 0.6],
            [0.34, -0.38, 0.62, 0.62],
            [0, 0.4, 0.82, 0.82]
        ]
    })
});
const forestTreeColorCache = new Map();

export function getMapOrientation(mapCode) {
    if (!Object.prototype.hasOwnProperty.call(MAP_ORIENTATIONS, mapCode)) {
        throw new RangeError(`Unknown map code: ${mapCode}`);
    }
    const orientation = MAP_ORIENTATIONS[mapCode];
    return orientation;
}

function validateOrientation(orientation) {
    if (
        orientation !== HEX_GRID_ORIENTATION.FLAT
        && orientation !== HEX_GRID_ORIENTATION.POINTY
    ) {
        throw new RangeError(`Unknown hex-grid orientation: ${orientation}`);
    }
}

export function getHexGridMetrics(radius, orientation = HEX_GRID_ORIENTATION.FLAT) {
    if (!Number.isFinite(radius) || radius <= 0) {
        throw new RangeError("Hexagon radius must be positive.");
    }
    validateOrientation(orientation);

    const hexWidth = orientation === HEX_GRID_ORIENTATION.FLAT
        ? radius * 2
        : Math.sqrt(3) * radius;
    const hexHeight = orientation === HEX_GRID_ORIENTATION.FLAT
        ? Math.sqrt(3) * radius
        : radius * 2;
    return {
        hexWidth,
        hexHeight,
        columnStep: orientation === HEX_GRID_ORIENTATION.FLAT
            ? hexWidth * 0.75
            : hexWidth,
        rowStep: orientation === HEX_GRID_ORIENTATION.FLAT
            ? hexHeight
            : radius * 1.5
    };
}

export function getHexGridBounds(
    columns,
    rows,
    radius,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    if (
        !Number.isInteger(columns)
        || columns < 1
        || !Number.isInteger(rows)
        || rows < 1
    ) {
        throw new RangeError("Grid dimensions must be positive integers.");
    }
    const { hexWidth, hexHeight, rowStep } = getHexGridMetrics(
        radius,
        orientation
    );

    if (orientation === HEX_GRID_ORIENTATION.FLAT) {
        const originX = radius;
        const originY = hexHeight / 2;
        return {
            left: originX - radius,
            right: originX + (columns - 1) * hexWidth * 0.75 + radius,
            top: originY - hexHeight / 2,
            bottom: originY
                + (rows - 1) * hexHeight
                + ((columns - 1) % 2) * hexHeight * 0.5
                + hexHeight / 2
        };
    }

    const originX = hexWidth / 2;
    const originY = radius;
    return {
        left: originX - hexWidth / 2,
        right: originX
            + (columns - 1) * hexWidth
            + hexWidth / 2
            + ((rows - 1) % 2) * hexWidth / 2,
        top: originY - radius,
        bottom: originY + (rows - 1) * rowStep + radius
    };
}

export function getHexNeighborCoordinates(
    cell,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    validateOrientation(orientation);
    if (orientation === HEX_GRID_ORIENTATION.POINTY) {
        const diagonalColumn = cell.y % 2 === 0 ? -1 : 1;
        return [
            { x: cell.x - 1, y: cell.y },
            { x: cell.x + 1, y: cell.y },
            { x: cell.x, y: cell.y - 1 },
            { x: cell.x, y: cell.y + 1 },
            { x: cell.x + diagonalColumn, y: cell.y - 1 },
            { x: cell.x + diagonalColumn, y: cell.y + 1 }
        ];
    }

    const diagonalRow = cell.x % 2 === 0 ? -1 : 1;
    return [
        { x: cell.x, y: cell.y - 1 },
        { x: cell.x, y: cell.y + 1 },
        { x: cell.x - 1, y: cell.y },
        { x: cell.x - 1, y: cell.y + diagonalRow },
        { x: cell.x + 1, y: cell.y },
        { x: cell.x + 1, y: cell.y + diagonalRow }
    ];
}

export function getHexCellCenter(
    cell,
    radius,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    if (!Number.isFinite(radius) || radius <= 0) {
        throw new RangeError("Hexagon radius must be positive.");
    }
    validateOrientation(orientation);
    if (orientation === HEX_GRID_ORIENTATION.POINTY) {
        const hexWidth = Math.sqrt(3) * radius;
        return {
            x: hexWidth / 2 + cell.x * hexWidth
                + (cell.y % 2) * hexWidth / 2,
            y: radius + cell.y * radius * 1.5
        };
    }

    const hexHeight = Math.sqrt(3) * radius;
    return {
        x: radius + cell.x * radius * 1.5,
        y: hexHeight / 2 + cell.y * hexHeight
            + (cell.x % 2) * hexHeight / 2
    };
}

export function getHexCellAt(
    mapX,
    mapY,
    columns,
    rows,
    radius,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    const { hexWidth, hexHeight, columnStep, rowStep } = getHexGridMetrics(
        radius,
        orientation
    );
    const originX = orientation === HEX_GRID_ORIENTATION.FLAT
        ? radius
        : hexWidth / 2;
    const originY = orientation === HEX_GRID_ORIENTATION.FLAT
        ? hexHeight / 2
        : radius;

    if (orientation === HEX_GRID_ORIENTATION.FLAT) {
        const firstColumn = Math.max(
            0,
            Math.ceil((mapX - originX - radius) / columnStep)
        );
        const lastColumn = Math.min(
            columns - 1,
            Math.floor((mapX - originX + radius) / columnStep)
        );

        for (let x = firstColumn; x <= lastColumn; x += 1) {
            const columnY = originY + (x % 2) * hexHeight * 0.5;
            const firstRow = Math.max(
                0,
                Math.ceil((mapY - columnY - hexHeight * 0.5) / rowStep)
            );
            const lastRow = Math.min(
                rows - 1,
                Math.floor((mapY - columnY + hexHeight * 0.5) / rowStep)
            );

            for (let y = firstRow; y <= lastRow; y += 1) {
                const center = getHexCellCenter({ x, y }, radius, orientation);
                const relativeX = Math.abs(mapX - center.x);
                const relativeY = Math.abs(mapY - center.y);
                if (
                    relativeY <= hexHeight * 0.5
                    && relativeX <= radius - relativeY / Math.sqrt(3)
                ) {
                    return { x, y };
                }
            }
        }
        return null;
    }

    const firstRow = Math.max(
        0,
        Math.ceil((mapY - originY - radius) / rowStep)
    );
    const lastRow = Math.min(
        rows - 1,
        Math.floor((mapY - originY + radius) / rowStep)
    );
    for (let y = firstRow; y <= lastRow; y += 1) {
        const rowX = originX + (y % 2) * hexWidth / 2;
        const firstColumn = Math.max(
            0,
            Math.ceil((mapX - rowX - hexWidth / 2) / columnStep)
        );
        const lastColumn = Math.min(
            columns - 1,
            Math.floor((mapX - rowX + hexWidth / 2) / columnStep)
        );
        for (let x = firstColumn; x <= lastColumn; x += 1) {
            const center = getHexCellCenter({ x, y }, radius, orientation);
            const relativeX = Math.abs(mapX - center.x);
            const relativeY = Math.abs(mapY - center.y);
            if (
                relativeX <= hexWidth * 0.5
                && relativeY <= radius - relativeX / Math.sqrt(3)
            ) {
                return { x, y };
            }
        }
    }
    return null;
}

function offsetToAxial(cell, orientation) {
    if (orientation === HEX_GRID_ORIENTATION.POINTY) {
        return { q: cell.x - Math.floor(cell.y / 2), r: cell.y };
    }
    return { q: cell.x, r: cell.y - Math.floor(cell.x / 2) };
}

function axialToOffset(q, r, orientation) {
    if (orientation === HEX_GRID_ORIENTATION.POINTY) {
        return { x: q + Math.floor(r / 2), y: r };
    }
    return { x: q, y: r + Math.floor(q / 2) };
}

export function getHexDistance(
    first,
    second,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    validateOrientation(orientation);
    const firstAxial = offsetToAxial(first, orientation);
    const secondAxial = offsetToAxial(second, orientation);
    const deltaQ = firstAxial.q - secondAxial.q;
    const deltaR = firstAxial.r - secondAxial.r;
    return Math.max(
        Math.abs(deltaQ),
        Math.abs(deltaR),
        Math.abs(deltaQ + deltaR)
    );
}

export function getDirectHexLine(
    start,
    end,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    const distance = getHexDistance(start, end, orientation);
    if (distance === 0) {
        return [{ x: start.x, y: start.y }];
    }

    const first = offsetToAxial(start, orientation);
    const last = offsetToAxial(end, orientation);
    const firstCube = { x: first.q, z: first.r, y: -first.q - first.r };
    const lastCube = { x: last.q, z: last.r, y: -last.q - last.r };
    const line = [];

    for (let step = 0; step <= distance; step += 1) {
        const ratio = step / distance;
        const x = firstCube.x + (lastCube.x - firstCube.x) * ratio;
        const y = firstCube.y + (lastCube.y - firstCube.y) * ratio;
        const z = firstCube.z + (lastCube.z - firstCube.z) * ratio;
        let roundedX = Math.round(x);
        let roundedY = Math.round(y);
        let roundedZ = Math.round(z);
        const xError = Math.abs(roundedX - x);
        const yError = Math.abs(roundedY - y);
        const zError = Math.abs(roundedZ - z);

        if (xError > yError && xError > zError) {
            roundedX = -roundedY - roundedZ;
        } else if (yError > zError) {
            roundedY = -roundedX - roundedZ;
        } else {
            roundedZ = -roundedX - roundedY;
        }
        line.push(axialToOffset(roundedX, roundedZ, orientation));
    }

    return line;
}

function getDesertPattern(context) {
    let patterns = desertPatternCache.get(context);
    if (!patterns) {
        patterns = new Map();
        desertPatternCache.set(context, patterns);
    }

    if (!patterns.has("sand")) {
        let texture = desertTextureCanvases.get("sand");
        if (!texture) {
            texture = document.createElement("canvas");
            texture.width = 64;
            texture.height = 64;
            const textureContext = texture.getContext("2d");
            if (!textureContext) {
                throw new Error("Unable to create the desert texture canvas context.");
            }

            for (const [x, y, spotRadius, tone] of DESERT_TEXTURE_SPOTS) {
                const radius = spotRadius * 0.6;
                const color = tone === "light"
                    ? "236, 220, 180"
                    : "74, 59, 35";
                const gradient = textureContext.createRadialGradient(
                    x,
                    y,
                    0,
                    x,
                    y,
                    radius
                );
                gradient.addColorStop(0, `rgba(${color}, 0.22)`);
                gradient.addColorStop(0.55, `rgba(${color}, 0.09)`);
                gradient.addColorStop(1, `rgba(${color}, 0)`);
                textureContext.fillStyle = gradient;
                textureContext.fillRect(
                    x - radius,
                    y - radius,
                    radius * 2,
                    radius * 2
                );
            }
            desertTextureCanvases.set("sand", texture);
        }

        const pattern = context.createPattern(texture, "repeat");
        if (!pattern) {
            throw new Error("Unable to create the desert texture pattern.");
        }
        patterns.set("sand", pattern);
    }

    return patterns.get("sand");
}

export function traceHexagonPath(context, geometry) {
    const {
        centerX,
        centerY,
        radius,
        width = radius * 2,
        height = Math.sqrt(3) * radius,
        orientation = HEX_GRID_ORIENTATION.FLAT
    } = geometry;
    validateOrientation(orientation);
    context.beginPath();
    if (orientation === HEX_GRID_ORIENTATION.POINTY) {
        context.moveTo(centerX, centerY - height / 2);
        context.lineTo(centerX + width / 2, centerY - height / 4);
        context.lineTo(centerX + width / 2, centerY + height / 4);
        context.lineTo(centerX, centerY + height / 2);
        context.lineTo(centerX - width / 2, centerY + height / 4);
        context.lineTo(centerX - width / 2, centerY - height / 4);
    } else {
        context.moveTo(centerX - radius, centerY);
        context.lineTo(centerX - radius / 2, centerY - height / 2);
        context.lineTo(centerX + radius / 2, centerY - height / 2);
        context.lineTo(centerX + radius, centerY);
        context.lineTo(centerX + radius / 2, centerY + height / 2);
        context.lineTo(centerX - radius / 2, centerY + height / 2);
    }
    context.closePath();
}

export function drawDesertTexture(context, geometry, cell) {
    const { centerX, centerY, radius, width, height } = geometry;
    const pattern = getDesertPattern(context);
    const duneVariation = (
        ((cell.x * 17 + cell.y * 31) % 5 + 5) % 5 - 2
    ) * radius * 0.025;

    context.save();
    traceHexagonPath(context, geometry);
    context.clip();

    context.fillStyle = pattern;
    context.fillRect(
        centerX - width / 2,
        centerY - height / 2,
        width,
        height
    );

    context.beginPath();
    context.moveTo(
        centerX - radius * 0.5,
        centerY - radius * 0.02 + duneVariation
    );
    context.quadraticCurveTo(
        centerX,
        centerY - radius * 0.46 + duneVariation,
        centerX + radius * 0.5,
        centerY - radius * 0.02 + duneVariation
    );
    context.strokeStyle = "rgba(73, 57, 35, 0.24)";
    context.lineWidth = Math.max(1.25, radius * 0.045);
    context.lineCap = "round";
    context.stroke();
    context.restore();

    traceHexagonPath(context, geometry);
}

export function drawSnowTexture(context, geometry, variant) {
    const { centerX, centerY, radius, width, height } = geometry;
    const pattern = getDesertPattern(context);
    const [offsetX, offsetY] = SNOW_CROSS_OFFSETS[variant] ?? [0, 0];

    context.save();
    traceHexagonPath(context, geometry);
    context.clip();
    context.fillStyle = pattern;
    context.fillRect(
        centerX - width / 2,
        centerY - height / 2,
        width,
        height
    );
    context.restore();

    traceHexagonPath(context, geometry);

    const crossX = centerX + offsetX * radius;
    const crossY = centerY + offsetY * radius;
    const crossHalfLength = radius * 0.1;
    context.save();
    context.lineCap = "round";
    context.beginPath();
    context.moveTo(crossX - crossHalfLength, crossY);
    context.lineTo(crossX + crossHalfLength, crossY);
    context.moveTo(crossX, crossY - crossHalfLength);
    context.lineTo(crossX, crossY + crossHalfLength);
    context.strokeStyle = "rgba(70, 76, 82, 0.55)";
    context.lineWidth = radius * 0.075;
    context.stroke();
    context.beginPath();
    context.moveTo(crossX - crossHalfLength, crossY);
    context.lineTo(crossX + crossHalfLength, crossY);
    context.moveTo(crossX, crossY - crossHalfLength);
    context.lineTo(crossX, crossY + crossHalfLength);
    context.strokeStyle = "#ffffff";
    context.lineWidth = radius * 0.04;
    context.stroke();
    context.restore();

    traceHexagonPath(context, geometry);
}

export function drawPlainMarks(context, geometry, variant) {
    const offsets = variant === 2 ? [-0.08, -0.02] : [0.08, 0.06];
    const { centerX, centerY, radius } = geometry;
    const markCenterX = centerX + offsets[0] * radius;
    const markCenterY = centerY + offsets[1] * radius;
    const halfWidth = radius * 0.06;
    const halfHeight = radius * 0.09;
    const markSpacing = radius * 0.18;

    context.save();
    context.beginPath();
    for (let index = 0; index < 2; index += 1) {
        const x = markCenterX + index * markSpacing;
        context.moveTo(x - halfWidth, markCenterY + halfHeight);
        context.lineTo(x + halfWidth, markCenterY - halfHeight);
    }
    context.strokeStyle = "rgba(235, 243, 228, 0.32)";
    context.lineWidth = radius * 0.075;
    context.lineCap = "round";
    context.stroke();
    context.restore();

    traceHexagonPath(context, geometry);
}

export function drawRoadNetwork(
    context,
    paintedCells,
    radius,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    const networkCells = new Map();
    const cityCells = [];
    for (const [key, paint] of paintedCells) {
        if (paint.terrainCode !== "road" && paint.terrainCode !== "city") {
            continue;
        }

        const [x, y] = key.split(";").map(Number);
        const cell = { x, y, terrainCode: paint.terrainCode };
        networkCells.set(key, cell);
        if (paint.terrainCode === "city") {
            cityCells.push(cell);
        }
    }
    if (networkCells.size === 0) {
        return;
    }

    context.save();
    context.beginPath();
    const isolatedRoads = [];
    let segmentCount = 0;
    for (const cell of networkCells.values()) {
        let neighborCount = 0;
        const center = getHexCellCenter(cell, radius, orientation);
        for (const neighborCoordinates of getHexNeighborCoordinates(
            cell,
            orientation
        )) {
            const neighbor = networkCells.get(
                `${neighborCoordinates.x};${neighborCoordinates.y}`
            );
            if (!neighbor) {
                continue;
            }

            neighborCount += 1;
            if (
                cell.x > neighbor.x
                || (cell.x === neighbor.x && cell.y > neighbor.y)
            ) {
                continue;
            }

            const neighborCenter = getHexCellCenter(
                neighbor,
                radius,
                orientation
            );
            context.moveTo(center.x, center.y);
            context.lineTo(neighborCenter.x, neighborCenter.y);
            segmentCount += 1;
        }

        if (neighborCount === 0 && cell.terrainCode === "road") {
            isolatedRoads.push(center);
        }
    }

    if (segmentCount > 0) {
        context.lineCap = "round";
        context.lineJoin = "round";
        context.strokeStyle = "rgba(18, 17, 14, 0.82)";
        context.lineWidth = radius * 0.22;
        context.stroke();
        context.strokeStyle = "rgba(224, 190, 113, 0.76)";
        context.lineWidth = radius * 0.14;
        context.stroke();
    }

    for (const center of isolatedRoads) {
        context.beginPath();
        context.arc(center.x, center.y, radius * 0.11, 0, Math.PI * 2);
        context.fillStyle = "rgba(18, 17, 14, 0.82)";
        context.fill();
        context.beginPath();
        context.arc(center.x, center.y, radius * 0.07, 0, Math.PI * 2);
        context.fillStyle = "rgba(224, 190, 113, 0.76)";
        context.fill();
    }

    const buildingWidth = radius * 0.16;
    const buildingGap = radius * 0.05;
    const buildingGroupWidth = buildingWidth * 3 + buildingGap * 2;
    const buildingBaseY = radius * 0.2;
    for (const cell of cityCells) {
        const center = getHexCellCenter(cell, radius, orientation);
        const firstBuildingX = center.x - buildingGroupWidth / 2;
        const sideBuildingHeight = radius * 0.27;
        const centerBuildingHeight = radius * 0.42;
        context.fillStyle = "#e8dec8";
        context.fillRect(
            firstBuildingX,
            center.y + buildingBaseY - sideBuildingHeight,
            buildingWidth,
            sideBuildingHeight
        );
        context.fillRect(
            firstBuildingX + buildingWidth + buildingGap,
            center.y + buildingBaseY - centerBuildingHeight,
            buildingWidth,
            centerBuildingHeight
        );
        context.fillRect(
            firstBuildingX + (buildingWidth + buildingGap) * 2,
            center.y + buildingBaseY - sideBuildingHeight,
            buildingWidth,
            sideBuildingHeight
        );

        const roofBaseY = center.y + buildingBaseY - centerBuildingHeight;
        context.beginPath();
        context.moveTo(center.x - buildingWidth * 0.65, roofBaseY);
        context.lineTo(center.x, roofBaseY - radius * 0.17);
        context.lineTo(center.x + buildingWidth * 0.65, roofBaseY);
        context.closePath();
        context.fillStyle = "#a94f3b";
        context.fill();
    }
    context.restore();
}

export function drawMountain(context, geometry) {
    const { centerX, centerY, radius } = geometry;
    const peakY = centerY - radius * 0.46;
    const baseY = centerY + radius * 0.32;
    const halfWidth = radius * 0.6;

    context.save();
    context.beginPath();
    context.moveTo(centerX, peakY);
    context.lineTo(centerX, baseY);
    context.lineTo(centerX - halfWidth, baseY);
    context.closePath();
    context.fillStyle = "#767883";
    context.fill();

    context.beginPath();
    context.moveTo(centerX, peakY);
    context.lineTo(centerX + halfWidth, baseY);
    context.lineTo(centerX, baseY);
    context.closePath();
    context.fillStyle = "#4f515b";
    context.fill();

    context.beginPath();
    context.moveTo(centerX, peakY);
    context.lineTo(centerX + radius * 0.2, centerY - radius * 0.2);
    context.lineTo(centerX + radius * 0.16, centerY - radius * 0.21);
    context.lineTo(centerX + radius * 0.035, centerY - radius * 0.27);
    context.lineTo(centerX - radius * 0.09, centerY - radius * 0.16);
    context.lineTo(centerX - radius * 0.2, centerY - radius * 0.2);
    context.closePath();
    context.fillStyle = "#cad0d7";
    context.fill();
    context.restore();
}

function getForestTreeColors(backgroundColor) {
    if (!forestTreeColorCache.has(backgroundColor)) {
        const match = /^#([\da-f]{6})$/i.exec(backgroundColor);
        if (!match) {
            throw new RangeError(`Invalid forest background color: ${backgroundColor}`);
        }

        const channels = [0, 2, 4].map((offset) => (
            Number.parseInt(match[1].slice(offset, offset + 2), 16)
        ));
        const makeShade = (sourceChannels, factor) => `#${sourceChannels.map((channel) => (
            Math.round(channel * factor).toString(16).padStart(2, "0")
        )).join("")}`;
        forestTreeColorCache.set(backgroundColor, {
            tree: makeShade(channels, 0.86),
            shadow: makeShade(channels, 0.74)
        });
    }

    return forestTreeColorCache.get(backgroundColor);
}

function drawTreeTriangle(context, x, y, width, height) {
    context.beginPath();
    context.moveTo(x, y - height / 2);
    context.lineTo(x + width / 2, y + height / 2);
    context.lineTo(x - width / 2, y + height / 2);
    context.closePath();
    context.fill();
}

export function drawForestTrees(
    context,
    geometry,
    terrainCode,
    variant,
    backgroundColor
) {
    const layout = FOREST_TREE_LAYOUTS[terrainCode]?.[variant];
    if (!layout) {
        return;
    }

    const isForestVariantOne = (
        terrainCode === "forest" && variant === 1
    );
    const isForestVariantTwo = (
        terrainCode === "forest" && variant === 2
    );
    const isForestVariantThree = (
        terrainCode === "forest" && variant === 3
    );
    const isForestVariantFour = (
        terrainCode === "forest" && variant === 4
    );
    const isDeepForestVariantOne = (
        terrainCode === "deep_forest" && variant === 1
    );
    const isDeepForestVariantTwo = (
        terrainCode === "deep_forest" && variant === 2
    );
    const isDeepForestVariantThree = (
        terrainCode === "deep_forest" && variant === 3
    );
    const isDeepForestVariantFour = (
        terrainCode === "deep_forest" && variant === 4
    );
    const hasCustomForestTrees = (
        isForestVariantOne
        || isForestVariantTwo
        || isForestVariantThree
        || isForestVariantFour
    );
    const hasEquilateralTrees = (
        hasCustomForestTrees
        || isDeepForestVariantOne
        || isDeepForestVariantTwo
        || isDeepForestVariantThree
        || isDeepForestVariantFour
    );
    const forestColors = getForestTreeColors(backgroundColor);
    const tree = isDeepForestVariantOne
        || isDeepForestVariantTwo
        || isDeepForestVariantThree
        || isDeepForestVariantFour
        ? "#31502a"
        : isForestVariantThree || isForestVariantFour
        ? "#3f6135"
        : hasCustomForestTrees
            ? "#456d49"
            : forestColors.tree;
    const shadow = isForestVariantOne
        ? "#294634"
        : isForestVariantTwo
            ? "#274333"
            : isForestVariantThree
                ? "#20361d"
                : isForestVariantFour
                    ? "#20361d"
                    : isDeepForestVariantOne
                        ? "#22361c"
                        : isDeepForestVariantTwo
                            ? "#192912"
                            : isDeepForestVariantThree
                                ? "#192912"
                                : isDeepForestVariantFour
                                    ? "#1e3217"
                                    : forestColors.shadow;
    const isDeepForest = terrainCode === "deep_forest";
    const baseWidth = geometry.radius * (
        isDeepForest ? 0.34 : isForestVariantThree ? 0.36 : 0.46
    );
    const baseHeight = geometry.radius * (isDeepForest ? 0.36 : 0.48);

    context.save();
    for (const [offsetX, offsetY, widthScale, heightScale] of layout) {
        const x = geometry.centerX + offsetX * geometry.radius;
        const y = geometry.centerY + offsetY * geometry.radius;
        const treeWidth = baseWidth * widthScale;
        const treeHeight = hasEquilateralTrees
            ? treeWidth * Math.sqrt(3) / 2
            : baseHeight * heightScale;
        const shadowWidth = treeWidth * 0.9;
        const shadowHeight = hasEquilateralTrees
            ? shadowWidth * Math.sqrt(3) / 2
            : treeHeight * 0.9;
        const shadowOffset = treeHeight * 0.14;

        context.fillStyle = shadow;
        drawTreeTriangle(
            context,
            x,
            y + shadowOffset,
            shadowWidth,
            shadowHeight
        );
        context.fillStyle = tree;
        drawTreeTriangle(context, x, y, treeWidth, treeHeight);
    }
    context.restore();
}

export function createHexGrid(canvas, options = {}) {
    if (!(canvas instanceof HTMLCanvasElement)) {
        throw new TypeError("A canvas element is required.");
    }

    const context = canvas.getContext("2d");
    if (!context) {
        throw new Error("Unable to create a 2D canvas context.");
    }

    const columns = options.columns ?? 100;
    const rows = options.rows ?? 100;
    const hexRadius = options.hexRadius ?? 42;
    const minZoom = options.minZoom ?? 0.1;
    const maxZoom = options.maxZoom ?? 3;
    const zoomFactor = options.zoomFactor ?? 1.15;
    const threeZoomOutSteps = zoomFactor ** 2;
    const isPhoneViewport = typeof window.matchMedia === "function"
        && window.matchMedia("(max-width: 700px)").matches;
    const recenterStartZoom = (
        isPhoneViewport
            ? options.mobileRecenterStartZoom ?? 0.4
            : options.recenterStartZoom ?? 0.6
    ) / threeZoomOutSteps;
    const coordinateZoomThreshold = (options.coordinateZoomThreshold ?? 0.75)
        / threeZoomOutSteps;
    const dragThreshold = 4;
    const mode = options.interactionMode ?? {};
    const interactionBlockers = options.interactionBlockers ?? [];
    const orientation = options.orientation ?? HEX_GRID_ORIENTATION.FLAT;
    const eventController = new AbortController();
    let resizeObserver;

    if (
        !Number.isInteger(columns)
        || columns < 1
        || !Number.isInteger(rows)
        || rows < 1
        || hexRadius <= 0
    ) {
        throw new RangeError("Grid dimensions and hexagon radius must be positive.");
    }
    if (
        minZoom <= 0
        || maxZoom < minZoom
        || recenterStartZoom <= minZoom
    ) {
        throw new RangeError("Zoom limits and recenter threshold are invalid.");
    }

    const { hexWidth, hexHeight, columnStep, rowStep } = getHexGridMetrics(
        hexRadius,
        orientation
    );
    const originX = orientation === HEX_GRID_ORIENTATION.FLAT
        ? hexRadius
        : hexWidth / 2;
    const originY = orientation === HEX_GRID_ORIENTATION.FLAT
        ? hexHeight / 2
        : hexRadius;
    const { left: mapLeft, right: mapRight, top: mapTop, bottom: mapBottom } = (
        getHexGridBounds(columns, rows, hexRadius, orientation)
    );

    let width = 0;
    let height = 0;
    let pixelRatio = 1;
    let initiallyCentered = false;
    let zoom = Math.max(
        minZoom,
        Math.min(maxZoom, options.initialZoom ?? INITIAL_ZOOM)
    );
    let offsetX = 0;
    let offsetY = 0;
    let hoveredCell = null;
    let selectedCell = null;
    let activePointer = null;
    let activePinch = null;
    let touchGestureBlocked = false;
    const touchPointers = new Map();
    let coordinatesVisible = options.showCoordinates ?? false;

    function sameCell(first, second) {
        return first?.x === second?.x && first?.y === second?.y;
    }

    function cellCenter(x, y) {
        return getHexCellCenter({ x, y }, hexRadius, orientation);
    }

    function cellAt(screenX, screenY) {
        const mapX = (screenX - offsetX) / zoom;
        const mapY = (screenY - offsetY) / zoom;
        return getHexCellAt(
            mapX,
            mapY,
            columns,
            rows,
            hexRadius,
            orientation
        );
    }

    function pointerIsInsideCanvas(event) {
        const bounds = canvas.getBoundingClientRect();
        return (
            event.clientX >= bounds.left
            && event.clientX <= bounds.right
            && event.clientY >= bounds.top
            && event.clientY <= bounds.bottom
            && !pointerIsOverInteractionBlocker(event)
        );
    }

    function pointerIsOverInteractionBlocker(event) {
        if (interactionBlockers.length === 0) {
            return false;
        }

        const element = document.elementFromPoint(event.clientX, event.clientY);
        return interactionBlockers.some((blocker) => blocker.contains(element));
    }

    function constrainAxis(offset, viewSize, mapStart, mapEnd) {
        const scaledMapSize = (mapEnd - mapStart) * zoom;
        if (scaledMapSize <= viewSize) {
            return (viewSize - scaledMapSize) / 2 - mapStart * zoom;
        }

        return Math.min(
            -mapStart * zoom,
            Math.max(viewSize - mapEnd * zoom, offset)
        );
    }

    function constrainOffsets() {
        offsetX = constrainAxis(offsetX, width, mapLeft, mapRight);
        offsetY = constrainAxis(offsetY, height, mapTop, mapBottom);
    }

    function canPan() {
        return (
            (mapRight - mapLeft) * zoom > width
            || (mapBottom - mapTop) * zoom > height
        );
    }

    function recenterOffset(anchorOffset, viewSize, mapStart, mapEnd, anchorWeight) {
        const centeredOffset = (
            viewSize - (mapEnd - mapStart) * zoom
        ) / 2 - mapStart * zoom;
        return centeredOffset + (anchorOffset - centeredOffset) * anchorWeight;
    }

    function drawHexagon(centerX, centerY, cell) {
        const isHovered = sameCell(cell, hoveredCell);
        const isSelected = sameCell(cell, selectedCell);
        const geometry = {
            centerX,
            centerY,
            radius: hexRadius,
            width: hexWidth,
            height: hexHeight,
            orientation
        };
        traceHexagonPath(context, geometry);
        options.onCellRender?.(context, cell, geometry);
        if (zoom >= coordinateZoomThreshold) {
            options.onCellDecoration?.(context, cell, geometry);
        }

        if (isHovered) {
            context.fillStyle = "rgba(255, 255, 255, 0.1)";
            context.fill();
        } else if (isSelected) {
            context.fillStyle = "rgba(216, 173, 97, 0.2)";
            context.fill();
        }

        context.strokeStyle = isHovered
            ? "rgba(255, 255, 255, 0.9)"
            : isSelected
                ? "#d8ad61"
                : "#394452";
        context.lineWidth = 1 / zoom;
        context.stroke();

        if (zoom >= coordinateZoomThreshold) {
            options.onCellOverlay?.(context, cell, geometry);
        }
        options.onCellBorder?.(context, cell, geometry);
    }

    function drawCellCoordinates(centerX, centerY, cell) {
        const fontSize = Math.max(9, Math.min(14, 12 * zoom));
        context.save();
        context.fillStyle = "#e6e6e6";
        context.strokeStyle = "#000000";
        context.lineWidth = 2 / zoom;
        context.font = `${fontSize / zoom}px Arial, sans-serif`;
        context.textAlign = "center";
        context.textBaseline = "middle";
        const coordinates = `${cell.x};${cell.y}`;
        context.strokeText(coordinates, centerX, centerY);
        context.fillText(coordinates, centerX, centerY);
        context.restore();
    }

    function drawGrid() {
        const bounds = canvas.getBoundingClientRect();
        width = bounds.width;
        height = bounds.height;
        if (width <= 0 || height <= 0) {
            return;
        }

        if (!initiallyCentered) {
            if (options.initialCenter) {
                const center = getHexCellCenter(
                    options.initialCenter,
                    hexRadius,
                    orientation
                );
                offsetX = width / 2 - center.x * zoom;
                offsetY = height / 2 - center.y * zoom;
            } else {
                offsetX = width / 2 - ((mapLeft + mapRight) / 2) * zoom;
                offsetY = height / 2 - ((mapTop + mapBottom) / 2) * zoom;
            }
            initiallyCentered = true;
        }
        constrainOffsets();
        pixelRatio = window.devicePixelRatio || 1;
        canvas.width = Math.round(width * pixelRatio);
        canvas.height = Math.round(height * pixelRatio);
        context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
        context.fillStyle = "#11161e";
        context.fillRect(0, 0, width, height);

        context.setTransform(
            pixelRatio * zoom,
            0,
            0,
            pixelRatio * zoom,
            pixelRatio * offsetX,
            pixelRatio * offsetY
        );
        const mapViewLeft = -offsetX / zoom;
        const mapViewTop = -offsetY / zoom;
        const mapViewRight = (width - offsetX) / zoom;
        const mapViewBottom = (height - offsetY) / zoom;
        const visibleCells = [];

        if (orientation === HEX_GRID_ORIENTATION.FLAT) {
            const firstColumn = Math.max(
                0,
                Math.ceil((mapViewLeft - originX - hexRadius) / columnStep)
            );
            const lastColumn = Math.min(
                columns - 1,
                Math.floor((mapViewRight - originX + hexRadius) / columnStep)
            );

            for (let x = firstColumn; x <= lastColumn; x += 1) {
                const columnY = originY + (x % 2) * hexHeight * 0.5;
                const firstRow = Math.max(
                    0,
                    Math.ceil(
                        (mapViewTop - columnY - hexHeight * 0.5) / hexHeight
                    )
                );
                const lastRow = Math.min(
                    rows - 1,
                    Math.floor(
                        (mapViewBottom - columnY + hexHeight * 0.5) / hexHeight
                    )
                );

                for (let y = firstRow; y <= lastRow; y += 1) {
                    const center = cellCenter(x, y);
                    const cell = { x, y };
                    drawHexagon(center.x, center.y, cell);
                    visibleCells.push({ center, cell });
                }
            }
        } else {
            const firstRow = Math.max(
                0,
                Math.ceil((mapViewTop - originY - hexRadius) / rowStep)
            );
            const lastRow = Math.min(
                rows - 1,
                Math.floor((mapViewBottom - originY + hexRadius) / rowStep)
            );

            for (let y = firstRow; y <= lastRow; y += 1) {
                const rowX = originX + (y % 2) * hexWidth * 0.5;
                const firstColumn = Math.max(
                    0,
                    Math.ceil(
                        (mapViewLeft - rowX - hexWidth * 0.5) / columnStep
                    )
                );
                const lastColumn = Math.min(
                    columns - 1,
                    Math.floor(
                        (mapViewRight - rowX + hexWidth * 0.5) / columnStep
                    )
                );

                for (let x = firstColumn; x <= lastColumn; x += 1) {
                    const center = cellCenter(x, y);
                    const cell = { x, y };
                    drawHexagon(center.x, center.y, cell);
                    visibleCells.push({ center, cell });
                }
            }
        }

        options.onMapOverlay?.(context, {
            hexRadius,
            zoom,
            orientation,
            minZoom,
            maxZoom,
            recenterStartZoom
        });
        if (zoom >= coordinateZoomThreshold && coordinatesVisible) {
            for (const { center, cell } of visibleCells) {
                drawCellCoordinates(center.x, center.y, cell);
            }
        }
    }

    function setHoveredCell(cell, event, redraw = true) {
        if (sameCell(cell, hoveredCell)) {
            return false;
        }

        hoveredCell = cell;
        options.onCellHover?.(cell, event, api);
        if (redraw) {
            drawGrid();
        }
        return true;
    }

    function zoomAt(nextZoom, screenX, screenY) {
        if (nextZoom === zoom) {
            return false;
        }

        const mapX = (screenX - offsetX) / zoom;
        const mapY = (screenY - offsetY) / zoom;
        const zoomingIn = nextZoom > zoom;
        zoom = nextZoom;
        const anchoredOffsetX = screenX - mapX * zoom;
        const anchoredOffsetY = screenY - mapY * zoom;
        const recenterProgress = Math.max(
            0,
            Math.min(
                1,
                (zoom - minZoom) / (recenterStartZoom - minZoom)
            )
        );
        const easedRecenterProgress = isPhoneViewport
            ? Math.sqrt(recenterProgress)
            : recenterProgress;
        const anchorWeight = easedRecenterProgress * easedRecenterProgress
            * (3 - 2 * easedRecenterProgress);
        offsetX = zoomingIn
            ? anchoredOffsetX
            : recenterOffset(
                anchoredOffsetX,
                width,
                mapLeft,
                mapRight,
                anchorWeight
            );
        offsetY = zoomingIn
            ? anchoredOffsetY
            : recenterOffset(
                anchoredOffsetY,
                height,
                mapTop,
                mapBottom,
                anchorWeight
            );
        constrainOffsets();
        return true;
    }

    function getTouchPoint(pointer) {
        return {
            clientX: pointer.clientX,
            clientY: pointer.clientY
        };
    }

    function updatePinch(event) {
        if (
            !activePinch
            || !activePinch.pointerIds.includes(event.pointerId)
        ) {
            return false;
        }

        if (pointerIsOverInteractionBlocker(event)) {
            cancelPointer(event);
            return true;
        }

        const first = touchPointers.get(activePinch.pointerIds[0]);
        const second = touchPointers.get(activePinch.pointerIds[1]);
        if (!first || !second) {
            return true;
        }

        event.preventDefault();
        const distance = Math.hypot(
            first.clientX - second.clientX,
            first.clientY - second.clientY
        );
        const nextZoom = Math.min(
            maxZoom,
            Math.max(
                minZoom,
                activePinch.startZoom * distance / activePinch.startDistance
            )
        );
        const bounds = canvas.getBoundingClientRect();
        const midpointX = (first.clientX + second.clientX) / 2 - bounds.left;
        const midpointY = (first.clientY + second.clientY) / 2 - bounds.top;
        const midpointDeltaX = midpointX - activePinch.lastMidpointX;
        const midpointDeltaY = midpointY - activePinch.lastMidpointY;
        offsetX += midpointDeltaX;
        offsetY += midpointDeltaY;
        activePinch.lastMidpointX = midpointX;
        activePinch.lastMidpointY = midpointY;
        const zoomChanged = zoomAt(nextZoom, midpointX, midpointY);
        if (!zoomChanged) {
            constrainOffsets();
        }
        if (zoomChanged || midpointDeltaX !== 0 || midpointDeltaY !== 0) {
            setHoveredCell(
                cellAt(midpointX, midpointY),
                event,
                false
            );
            drawGrid();
        }
        return true;
    }

    function updateHover(event, redraw = true) {
        const cell = pointerIsInsideCanvas(event)
            ? cellAt(event.offsetX, event.offsetY)
            : null;
        return setHoveredCell(cell, event, redraw);
    }

    function setSelectedCell(cell, event) {
        if (sameCell(cell, selectedCell)) {
            return;
        }

        selectedCell = cell;
        options.onSelectionChange?.(cell, event);
        drawGrid();
    }

    function pointerBehavior(event, cell) {
        const behavior = mode.getPointerBehavior?.(event, cell, api) ?? "pan";
        if (behavior !== "pan" && behavior !== "custom") {
            throw new Error(`Unsupported pointer behavior: ${behavior}`);
        }
        return behavior;
    }

    const api = {
        setCoordinatesVisible(visible) {
            coordinatesVisible = Boolean(visible);
            drawGrid();
        },
        setSelectedCell,
        getSelectedCell() {
            return selectedCell;
        },
        getHoveredCell() {
            return hoveredCell;
        },
        redraw: drawGrid,
        dispose() {
            activePointer = null;
            activePinch = null;
            touchPointers.clear();
            eventController.abort();
            resizeObserver.disconnect();
        }
    };

    canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) {
            return;
        }

        if (event.pointerType === "touch") {
            touchPointers.set(event.pointerId, getTouchPoint(event));
            if (touchGestureBlocked) {
                event.preventDefault();
                canvas.setPointerCapture(event.pointerId);
                return;
            }
            if (touchPointers.size >= 2) {
                touchGestureBlocked = true;
                event.preventDefault();
                canvas.setPointerCapture(event.pointerId);
                const pointerIds = Array.from(touchPointers.keys()).slice(0, 2);
                const first = touchPointers.get(pointerIds[0]);
                const second = touchPointers.get(pointerIds[1]);
                const bounds = canvas.getBoundingClientRect();
                const midpointX = (first.clientX + second.clientX) / 2
                    - bounds.left;
                const midpointY = (first.clientY + second.clientY) / 2
                    - bounds.top;
                cancelActivePointer(event);
                activePinch = {
                    pointerIds,
                    startDistance: Math.max(
                        1,
                        Math.hypot(
                            first.clientX - second.clientX,
                            first.clientY - second.clientY
                        )
                    ),
                    startZoom: zoom,
                    lastMidpointX: midpointX,
                    lastMidpointY: midpointY
                };
                return;
            }
        }

        if (activePointer || activePinch || touchGestureBlocked) {
            return;
        }

        event.preventDefault();
        const cell = pointerIsInsideCanvas(event)
            ? cellAt(event.offsetX, event.offsetY)
            : null;
        const behavior = pointerBehavior(event, cell);
        activePointer = {
            id: event.pointerId,
            startX: event.clientX,
            startY: event.clientY,
            lastX: event.clientX,
            lastY: event.clientY,
            behavior,
            canDrag: behavior === "pan" && canPan(),
            moved: false,
            dragging: false,
            deferredTouchDown: (
                event.pointerType === "touch" && behavior === "custom"
            ),
            startCell: cell,
            startEvent: event
        };
        canvas.setPointerCapture(event.pointerId);
        if (behavior === "custom" && !activePointer.deferredTouchDown) {
            mode.onPointerDown?.(cell, event, api);
        }
    }, { signal: eventController.signal });

    canvas.addEventListener("pointermove", (event) => {
        if (event.pointerType === "touch") {
            touchPointers.set(event.pointerId, getTouchPoint(event));
            if (updatePinch(event)) {
                return;
            }
        }

        const isActivePointer = (
            activePointer !== null
            && activePointer.id === event.pointerId
        );
        if (isActivePointer && pointerIsOverInteractionBlocker(event)) {
            cancelPointer(event);
            return;
        }

        if (isActivePointer) {
            const cell = pointerIsInsideCanvas(event)
                ? cellAt(event.offsetX, event.offsetY)
                : null;
            const behavior = pointerBehavior(event, cell);
            let deltaX = event.clientX - activePointer.lastX;
            let deltaY = event.clientY - activePointer.lastY;

            if (behavior !== activePointer.behavior) {
                const previousBehavior = activePointer.behavior;
                activePointer.behavior = behavior;
                activePointer.canDrag = behavior === "pan" && canPan();
                activePointer.dragging = false;
                activePointer.lastX = event.clientX;
                activePointer.lastY = event.clientY;
                deltaX = 0;
                deltaY = 0;
                mode.onPointerBehaviorChange?.(
                    previousBehavior,
                    behavior,
                    cell,
                    event,
                    api
                );
            } else {
                activePointer.lastX = event.clientX;
                activePointer.lastY = event.clientY;
            }

            if (
                !activePointer.moved
                && Math.hypot(
                    event.clientX - activePointer.startX,
                    event.clientY - activePointer.startY
                ) >= dragThreshold
            ) {
                activePointer.moved = true;
            }

            if (activePointer.canDrag && activePointer.moved) {
                activePointer.dragging = true;
            }

            if (activePointer.dragging) {
                offsetX += deltaX;
                offsetY += deltaY;
                constrainOffsets();
                updateHover(event, false);
                drawGrid();
                return;
            }

            if (activePointer.behavior === "custom") {
                if (activePointer.deferredTouchDown) {
                    mode.onPointerDown?.(
                        activePointer.startCell,
                        activePointer.startEvent,
                        api
                    );
                    activePointer.deferredTouchDown = false;
                }
                setHoveredCell(cell, event);
                mode.onPointerMove?.(cell, event, api);
                return;
            }
        }

        updateHover(event);
    }, { signal: eventController.signal });

    canvas.addEventListener("pointerup", (event) => {
        const wasPinching = activePinch?.pointerIds.includes(event.pointerId)
            ?? false;
        if (event.pointerType === "touch") {
            touchPointers.delete(event.pointerId);
            if (touchPointers.size === 0) {
                touchGestureBlocked = false;
            }
        }
        if (wasPinching) {
            activePinch = null;
            return;
        }

        if (!activePointer || activePointer.id !== event.pointerId) {
            return;
        }
        if (pointerIsOverInteractionBlocker(event)) {
            cancelPointer(event);
            return;
        }

        const pointer = activePointer;
        activePointer = null;
        const cell = pointerIsInsideCanvas(event)
            ? cellAt(event.offsetX, event.offsetY)
            : null;
        if (pointer.behavior === "custom") {
            if (pointer.deferredTouchDown) {
                mode.onPointerDown?.(
                    pointer.startCell,
                    pointer.startEvent,
                    api
                );
            }
            mode.onPointerUp?.(cell, event, api);
        } else if (!pointer.moved && pointerIsInsideCanvas(event)) {
            if (typeof mode.onCellClick === "function") {
                mode.onCellClick(cell, event, api);
            } else {
                selectedCell = cell;
                options.onSelectionChange?.(cell, event);
            }
        }

        setHoveredCell(cell, event, false);
        drawGrid();
    }, { signal: eventController.signal });

    function cancelActivePointer(event) {
        if (!activePointer) {
            return;
        }

        const pointer = activePointer;
        activePointer = null;
        if (pointer.behavior === "custom") {
            mode.onPointerCancel?.(event, api);
        }
        setHoveredCell(null, event, false);
        drawGrid();
    }

    function cancelPointer(event) {
        if (event.pointerType === "touch") {
            touchPointers.delete(event.pointerId);
            if (touchPointers.size === 0) {
                touchGestureBlocked = false;
            }
            if (activePinch?.pointerIds.includes(event.pointerId)) {
                activePinch = null;
            }
        }
        if (!activePointer || activePointer.id !== event.pointerId) {
            return;
        }

        cancelActivePointer(event);
    }

    canvas.addEventListener(
        "pointercancel",
        cancelPointer,
        { signal: eventController.signal }
    );
    canvas.addEventListener(
        "lostpointercapture",
        cancelPointer,
        { signal: eventController.signal }
    );
    canvas.addEventListener("pointerleave", (event) => {
        setHoveredCell(null, event);
    }, { signal: eventController.signal });

    canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        if (event.deltaY === 0) {
            return;
        }

        const nextZoom = Math.min(
            maxZoom,
            Math.max(
                minZoom,
                zoom * (event.deltaY < 0 ? zoomFactor : 1 / zoomFactor)
            )
        );
        if (!zoomAt(nextZoom, event.offsetX, event.offsetY)) {
            return;
        }
        setHoveredCell(
            pointerIsInsideCanvas(event)
                ? cellAt(event.offsetX, event.offsetY)
                : null,
            event,
            false
        );
        drawGrid();
    }, { passive: false, signal: eventController.signal });

    resizeObserver = new ResizeObserver(drawGrid);
    resizeObserver.observe(canvas);
    drawGrid();
    return api;
}
