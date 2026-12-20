import {
    getDirectHexLine,
    getHexDistance,
    getHexNeighborCoordinates,
    HEX_GRID_ORIENTATION
} from "./hex-grid.js";
import { TERRAIN_CATALOG } from "./terrain-catalog.js";

const TERRAIN_COSTS = new Map(
    TERRAIN_CATALOG.map((terrain) => [terrain.code, terrain.entryCost])
);
const MINIMUM_TERRAIN_COST = Math.min(...TERRAIN_COSTS.values());

function isValidCoordinate(cell) {
    return (
        cell !== null
        && Number.isInteger(cell.x)
        && Number.isInteger(cell.y)
        && cell.x >= 0
        && cell.y >= 0
    );
}

function getCellKey(cell) {
    return `${cell.x};${cell.y}`;
}

function getCellCost(cell, availableCells) {
    const terrain = availableCells.get(getCellKey(cell));
    if (!terrain) {
        return null;
    }

    return TERRAIN_COSTS.get(terrain.terrainCode) ?? null;
}

export function calculateRouteCost(routeCells, availableCells) {
    if (
        !Array.isArray(routeCells)
        || routeCells.length === 0
        || !(availableCells instanceof Map)
    ) {
        return null;
    }

    let totalCost = 0;
    for (let index = 0; index < routeCells.length; index += 1) {
        const cell = routeCells[index];
        if (!isValidCoordinate(cell) || !availableCells.has(getCellKey(cell))) {
            return null;
        }
        if (index > 0) {
            const cost = getCellCost(cell, availableCells);
            if (cost === null) {
                return null;
            }
            totalCost += cost;
        }
    }
    return totalCost;
}

export function findDirectRoute(
    start,
    end,
    availableCells,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    if (
        !isValidCoordinate(start)
        || !isValidCoordinate(end)
        || !(availableCells instanceof Map)
        || !availableCells.has(getCellKey(start))
        || !availableCells.has(getCellKey(end))
    ) {
        return null;
    }

    const cells = getDirectHexLine(start, end, orientation);
    const totalCost = calculateRouteCost(cells, availableCells);
    return totalCost === null ? null : { cells, totalCost };
}

class MinHeap {
    constructor() {
        this.items = [];
    }

    push(item) {
        this.items.push(item);
        let index = this.items.length - 1;
        while (index > 0) {
            const parent = Math.floor((index - 1) / 2);
            if (this.items[parent].priority <= item.priority) {
                break;
            }
            this.items[index] = this.items[parent];
            index = parent;
        }
        this.items[index] = item;
    }

    pop() {
        if (this.items.length === 0) {
            return null;
        }

        const first = this.items[0];
        const last = this.items.pop();
        if (this.items.length > 0) {
            let index = 0;
            while (true) {
                const left = index * 2 + 1;
                const right = left + 1;
                if (left >= this.items.length) {
                    break;
                }

                const child = right < this.items.length
                    && this.items[right].priority < this.items[left].priority
                    ? right
                    : left;
                if (this.items[child].priority >= last.priority) {
                    break;
                }
                this.items[index] = this.items[child];
                index = child;
            }
            this.items[index] = last;
        }
        return first;
    }

    get size() {
        return this.items.length;
    }
}

export function findOptimalRoute(
    start,
    end,
    availableCells,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    if (
        !isValidCoordinate(start)
        || !isValidCoordinate(end)
        || !(availableCells instanceof Map)
        || !availableCells.has(getCellKey(start))
        || !availableCells.has(getCellKey(end))
    ) {
        return null;
    }

    const startKey = getCellKey(start);
    const endKey = getCellKey(end);
    const frontier = new MinHeap();
    const previousCells = new Map();
    const bestCosts = new Map([[startKey, 0]]);
    frontier.push({
        cell: start,
        key: startKey,
        cost: 0,
        priority: getHexDistance(start, end, orientation)
            * MINIMUM_TERRAIN_COST
    });

    while (frontier.size > 0) {
        const current = frontier.pop();
        if (current.cost !== bestCosts.get(current.key)) {
            continue;
        }
        if (current.key === endKey) {
            const cells = [current.cell];
            let key = current.key;
            while (key !== startKey) {
                const previous = previousCells.get(key);
                if (!previous) {
                    return null;
                }
                cells.push(previous.cell);
                key = previous.key;
            }
            cells.reverse();
            return { cells, totalCost: current.cost };
        }

        for (const neighbor of getHexNeighborCoordinates(
            current.cell,
            orientation
        )) {
            const neighborKey = getCellKey(neighbor);
            const entryCost = getCellCost(neighbor, availableCells);
            if (entryCost === null) {
                continue;
            }

            const nextCost = current.cost + entryCost;
            const bestKnownCost = bestCosts.get(neighborKey);
            if (bestKnownCost !== undefined && nextCost >= bestKnownCost) {
                continue;
            }

            bestCosts.set(neighborKey, nextCost);
            previousCells.set(neighborKey, {
                cell: current.cell,
                key: current.key
            });
            frontier.push({
                cell: neighbor,
                key: neighborKey,
                cost: nextCost,
                priority: nextCost + getHexDistance(
                    neighbor,
                    end,
                    orientation
                ) * MINIMUM_TERRAIN_COST
            });
        }
    }

    return null;
}

export function findOptimalRouteThroughPoints(
    points,
    availableCells,
    orientation = HEX_GRID_ORIENTATION.FLAT
) {
    if (!Array.isArray(points) || points.length < 2) {
        return null;
    }

    const cells = [];
    let totalCost = 0;
    for (let index = 0; index < points.length - 1; index += 1) {
        const segment = findOptimalRoute(
            points[index],
            points[index + 1],
            availableCells,
            orientation
        );
        if (!segment) {
            return null;
        }

        const segmentCells = index === 0
            ? segment.cells
            : segment.cells.slice(1);
        for (const cell of segmentCells) {
            cells.push(cell);
        }
        totalCost += segment.totalCost;
    }

    return { cells, totalCost };
}
