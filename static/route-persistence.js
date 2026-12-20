function isObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
}

async function readJson(response, description) {
    try {
        return await response.json();
    } catch (error) {
        throw new Error(`${description} : réponse JSON invalide.`, { cause: error });
    }
}

function isPositiveInteger(value) {
    return Number.isInteger(value) && value > 0;
}

function validateSavedSteps(steps, expectedCount) {
    if (!Array.isArray(steps) || steps.length !== expectedCount) {
        return false;
    }
    const positions = new Set();
    const ids = new Set();
    for (const step of steps) {
        if (
            !isObject(step)
            || !isPositiveInteger(step.id)
            || !Number.isInteger(step.position)
            || step.position < 0
            || positions.has(step.position)
            || ids.has(step.id)
        ) {
            return false;
        }
        positions.add(step.position);
        ids.add(step.id);
    }
    return (
        positions.size === expectedCount
        && Array.from({ length: expectedCount }, (_, index) => positions.has(index))
            .every(Boolean)
    );
}

async function describeHttpError(response, action) {
    let detail = "";
    try {
        const body = await response.json();
        if (isObject(body) && typeof body.detail === "string") {
            detail = ` ${body.detail}`;
        }
    } catch {
        // The status code remains useful when the server does not return JSON.
    }
    return new Error(`${action} (HTTP ${response.status}).${detail}`);
}

export async function saveRouteRecord({
    fetcher,
    mapCode,
    existingId,
    payload
}) {
    let mapResponse;
    try {
        mapResponse = await fetcher(
            `/api/admin/cartes/${encodeURIComponent(mapCode)}`,
            {
                credentials: "same-origin",
                headers: { Accept: "application/json" }
            }
        );
    } catch (error) {
        throw new Error(
            `Connexion impossible pendant le chargement du plan : ${error.message}`,
            { cause: error }
        );
    }
    if (!mapResponse.ok) {
        throw await describeHttpError(mapResponse, "Impossible de charger le plan");
    }

    const mapData = await readJson(mapResponse, "Impossible de lire les données du plan");
    if (
        !isObject(mapData)
        || mapData.code !== mapCode
        || !isPositiveInteger(mapData.id)
    ) {
        throw new Error("Le serveur a renvoyé des données de plan invalides.");
    }
    if (
        !isObject(payload)
        || !Array.isArray(payload.etapes)
        || payload.etapes.length < 2
        || payload.etapes.some((step) => (
            !isObject(step)
            || !Number.isInteger(step.x)
            || !Number.isInteger(step.y)
        ))
    ) {
        throw new Error("Les points du trajet sont incomplets ou invalides.");
    }

    const requestPayload = {
        ...payload,
        etapes: payload.etapes.map((step) => ({
            ...step,
            carte_id: mapData.id
        }))
    };
    const method = existingId ? "PUT" : "POST";
    const url = existingId ? `/api/trajets/${existingId}` : "/api/trajets";
    let response;
    try {
        response = await fetcher(url, {
            method,
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                Accept: "application/json"
            },
            body: JSON.stringify(requestPayload)
        });
    } catch (error) {
        const failure = new Error(
            `Connexion interrompue pendant l’enregistrement : ${error.message}`,
            { cause: error }
        );
        failure.outcomeUnknown = !existingId;
        throw failure;
    }
    if (!response.ok) {
        const error = await describeHttpError(response, "Le serveur a refusé l’enregistrement");
        error.outcomeUnknown = !existingId && response.status >= 500;
        throw error;
    }

    let saved;
    try {
        saved = await readJson(response, "Impossible de lire la confirmation du serveur");
    } catch (error) {
        error.outcomeUnknown = !existingId;
        throw error;
    }
    if (!isObject(saved) || !isPositiveInteger(saved.id)) {
        const error = new Error("La confirmation du serveur ne contient pas d’identifiant de trajet valide.");
        error.outcomeUnknown = !existingId;
        throw error;
    }
    if (existingId && saved.id !== existingId) {
        throw new Error("Le serveur a renvoyé un identifiant différent du trajet modifié.");
    }
    if (!validateSavedSteps(saved.etapes, requestPayload.etapes.length)) {
        const error = new Error("La confirmation du serveur ne contient pas les identifiants attendus pour les étapes.");
        error.routeId = saved.id;
        error.outcomeUnknown = !existingId;
        throw error;
    }

    return {
        saved,
        orderedSteps: [...saved.etapes].sort((left, right) => left.position - right.position)
    };
}
