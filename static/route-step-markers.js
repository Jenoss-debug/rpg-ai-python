import { getHexCellCenter } from "./hex-grid.js";

export function drawRoutePath(context, points, radius, orientation) {
    if (points.length < 2) return;

    context.save();
    context.beginPath();
    points.forEach((point, index) => {
        const center = getHexCellCenter(point, radius, orientation);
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

export function drawRouteStepDiamonds(context, steps, radius, orientation) {
    for (const step of steps) {
        const center = getHexCellCenter(step, radius, orientation);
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
        context.restore();
    }
}

export function drawRouteStepNumbers(
    context,
    steps,
    radius,
    orientation,
    zoom
) {
    const grouped = new Map();
    steps.forEach((step, index) => {
        const key = `${step.x};${step.y}`;
        const group = grouped.get(key) ?? [];
        group.push({ step, number: index + 1 });
        grouped.set(key, group);
    });

    for (const group of grouped.values()) {
        group.forEach(({ step, number }, index) => {
            const center = getHexCellCenter(step, radius, orientation);
            const angle = Math.PI * (index + 1) / (group.length + 1);
            const markerRadius = 9 / zoom;
            const offsetRadius = group.length > 1 ? radius * 0.3 : radius * 0.28;
            const markerX = center.x + Math.cos(angle) * offsetRadius;
            const markerY = center.y + Math.sin(angle) * offsetRadius;

            context.save();
            context.beginPath();
            context.arc(markerX, markerY, markerRadius, 0, Math.PI * 2);
            context.fillStyle = "#294e70";
            context.fill();
            context.strokeStyle = "#f5d28a";
            context.lineWidth = 2 / zoom;
            context.stroke();
            context.fillStyle = "#ffffff";
            context.font = `bold ${10 / zoom}px Arial, sans-serif`;
            context.textAlign = "center";
            context.textBaseline = "middle";
            context.fillText(String(number), markerX, markerY);
            context.restore();
        });
    }
}
