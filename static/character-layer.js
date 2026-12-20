import {
    getHexCellCenter,
    getHexGridMetrics,
    traceHexagonPath
} from "./hex-grid.js";

const DEFAULT_PORTRAIT = "/static/images/LogoMR03.png";
const MINIMUM_ZOOM_SCREEN_RADIUS = 18.5;
const imageCache = new Map();

function getBorderColor(personnage) {
    if (personnage.clan === "Portail") return "#F48FB1";
    if (personnage.famille === "Soldats" || personnage.famille === "Héros") return "#228B22";
    if (personnage.famille === "Diablotins" || personnage.famille === "Démons") return "#C62828";
    if (personnage.famille === "Chérubins" || personnage.famille === "Anges") return "#64B5F6";
    if (personnage.famille === "Parias") return "#7E57C2";
    if (!personnage.image_url || personnage.image_url === DEFAULT_PORTRAIT) {
        return "#000000";
    }
    return "#000000";
}

function loadPortrait(url, onLoad) {
    if (imageCache.has(url)) return imageCache.get(url);
    const image = new Image();
    image.decoding = "async";
    image.addEventListener("load", onLoad, { once: true });
    image.src = url;
    imageCache.set(url, image);
    return image;
}

function smoothStep(progress) {
    const boundedProgress = Math.max(0, Math.min(1, progress));
    return boundedProgress * boundedProgress * (3 - 2 * boundedProgress);
}

function getZoomInMultiplier(zoom, maxZoom) {
    if (zoom <= 1) return 1;
    const maxZoomProgress = maxZoom > 1
        ? (zoom - 1) / (maxZoom - 1)
        : 1;
    return 1 + smoothStep(maxZoomProgress);
}

export function createCharacterLayer() {
    let personnages = [];
    let visible = true;
    let redraw = () => {};

    return {
        setRedraw(callback) {
            redraw = callback;
        },
        getPersonnages() {
            return personnages;
        },
        setPersonnages(next) {
            personnages = Array.isArray(next) ? next : [];
            visible = true;
            personnages.forEach((personnage) => {
                loadPortrait(personnage.image_url || DEFAULT_PORTRAIT, redraw);
            });
        },
        clear() {
            visible = false;
        },
        draw(
            context,
            { hexRadius, orientation, zoom, minZoom, maxZoom, recenterStartZoom }
        ) {
            if (!visible || personnages.length === 0) return;
            const metrics = getHexGridMetrics(hexRadius, orientation);
            const apothem = Math.min(metrics.hexWidth, metrics.hexHeight) / 2;
            let borderWidth = 2.5 / Math.pow(Math.max(1, zoom), 1.3);
            let outerRadius = Math.max(
                0,
                apothem * (zoom > 1 ? 1 / Math.pow(zoom, 1.5) : 1)
                    - 1.5 / zoom
            ) * getZoomInMultiplier(zoom, maxZoom);
            if (zoom < recenterStartZoom) {
                const thresholdRadius = Math.max(
                    0,
                    apothem * (
                        recenterStartZoom > 1
                            ? 1 / Math.pow(recenterStartZoom, 1.5)
                            : 1
                    ) - 1.5 / recenterStartZoom
                ) * getZoomInMultiplier(recenterStartZoom, maxZoom);
                const thresholdScreenRadius = (
                    thresholdRadius * recenterStartZoom
                );
                const recenterProgress = Math.max(
                    0,
                    Math.min(
                        1,
                        (recenterStartZoom - zoom)
                            / (recenterStartZoom - minZoom)
                    )
                );
                const screenRadius = thresholdScreenRadius
                    + (MINIMUM_ZOOM_SCREEN_RADIUS - thresholdScreenRadius)
                        * recenterProgress;
                outerRadius = screenRadius / zoom;

                const thresholdBorderWidth = (
                    2.5 / Math.pow(Math.max(1, recenterStartZoom), 1.3)
                );
                const screenBorderWidth = thresholdBorderWidth * recenterStartZoom
                    + (2 - thresholdBorderWidth * recenterStartZoom)
                        * recenterProgress;
                borderWidth = screenBorderWidth / zoom;
            }
            const portraitRadius = Math.max(
                0,
                outerRadius - borderWidth / 2
            );

            for (const personnage of personnages) {
                const center = getHexCellCenter(
                    { x: personnage.x, y: personnage.y },
                    hexRadius,
                    orientation
                );
                const image = loadPortrait(
                    personnage.image_url || DEFAULT_PORTRAIT,
                    redraw
                );
                if (personnage.clan === "Portail") {
                    const geometry = {
                        centerX: center.x,
                        centerY: center.y,
                        radius: hexRadius,
                        width: metrics.hexWidth,
                        height: metrics.hexHeight,
                        orientation
                    };
                    context.save();
                    traceHexagonPath(context, geometry);
                    context.clip();
                    if (image.complete && image.naturalWidth > 0) {
                        const sourceSide = Math.min(
                            image.naturalWidth,
                            image.naturalHeight
                        );
                        const sourceX = (
                            image.naturalWidth - sourceSide
                        ) / 2;
                        const sourceY = (
                            image.naturalHeight - sourceSide
                        ) / 2;
                        context.drawImage(
                            image,
                            sourceX,
                            sourceY,
                            sourceSide,
                            sourceSide,
                            center.x - metrics.hexWidth / 2,
                            center.y - metrics.hexHeight / 2,
                            metrics.hexWidth,
                            metrics.hexHeight
                        );
                    } else {
                        context.fillStyle = "#f5ecd9";
                        context.fillRect(
                            center.x - metrics.hexWidth / 2,
                            center.y - metrics.hexHeight / 2,
                            metrics.hexWidth,
                            metrics.hexHeight
                        );
                    }
                    context.restore();

                    context.save();
                    traceHexagonPath(context, geometry);
                    context.strokeStyle = getBorderColor(personnage);
                    context.lineWidth = 2.5 / Math.max(1, zoom);
                    context.stroke();
                    context.restore();
                    continue;
                }
                context.save();
                context.beginPath();
                context.arc(center.x, center.y, portraitRadius, 0, Math.PI * 2);
                context.clip();
                if (image.complete && image.naturalWidth > 0) {
                    const sourceSide = Math.min(image.naturalWidth, image.naturalHeight);
                    const sourceX = (image.naturalWidth - sourceSide) / 2;
                    const sourceY = (image.naturalHeight - sourceSide) / 2;
                    context.drawImage(
                        image,
                        sourceX,
                        sourceY,
                        sourceSide,
                        sourceSide,
                        center.x - portraitRadius,
                        center.y - portraitRadius,
                        portraitRadius * 2,
                        portraitRadius * 2
                    );
                } else {
                    context.fillStyle = "#f5ecd9";
                    context.fillRect(
                        center.x - portraitRadius,
                        center.y - portraitRadius,
                        portraitRadius * 2,
                        portraitRadius * 2
                    );
                }
                context.restore();

                context.save();
                context.beginPath();
                context.arc(
                    center.x,
                    center.y,
                    outerRadius - borderWidth / 2,
                    0,
                    Math.PI * 2
                );
                context.strokeStyle = getBorderColor(personnage);
                context.lineWidth = borderWidth;
                context.stroke();
                context.restore();
            }
        }
    };
}
