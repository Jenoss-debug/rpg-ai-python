import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const source = await readFile(
    new URL("../static/route-persistence.js", import.meta.url),
    "utf8",
);
const moduleUrl = `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`;
const { saveRouteRecord } = await import(moduleUrl);

const payload = {
    nom: "Essai",
    mission_id: null,
    etapes: [
        { id: null, x: 2, y: 3, commentaire: "Départ" },
        { id: null, x: 5, y: 7, commentaire: "Arrivée" },
    ],
};

function jsonResponse(data, status = 200) {
    return {
        ok: status >= 200 && status < 300,
        status,
        async json() {
            return data;
        },
    };
}

async function test(name, run) {
    await run();
    console.log(`ok - ${name}`);
}

await test("creates a route with its map ID and ordered step IDs", async () => {
    const calls = [];
    const fetcher = async (url, options) => {
        calls.push({ url, options });
        if (url.startsWith("/api/admin/cartes/")) {
            return jsonResponse({ id: 4, code: "terres_neutres" });
        }
        return jsonResponse({
            id: 13,
            statut: "brouillon",
            etapes: [{ id: 31, position: 0 }, { id: 32, position: 1 }],
        });
    };

    const result = await saveRouteRecord({
        fetcher,
        mapCode: "terres_neutres",
        existingId: null,
        payload,
    });

    assert.equal(calls[0].url, "/api/admin/cartes/terres_neutres");
    assert.equal(calls[1].url, "/api/trajets");
    assert.equal(calls[1].options.method, "POST");
    assert.deepEqual(
        JSON.parse(calls[1].options.body).etapes.map((step) => step.carte_id),
        [4, 4],
    );
    assert.deepEqual(
        JSON.parse(calls[1].options.body).etapes.map((step) => step.commentaire),
        ["Départ", "Arrivée"],
    );
    assert.equal(result.saved.id, 13);
    assert.deepEqual(result.orderedSteps.map((step) => step.id), [31, 32]);
});

await test("updates an existing route using its ID and preserves step IDs", async () => {
    const calls = [];
    const fetcher = async (url, options) => {
        calls.push({ url, options });
        return url.startsWith("/api/admin/cartes/")
            ? jsonResponse({ id: 4, code: "terres_neutres" })
            : jsonResponse({
                id: 13,
                etapes: [
                    { id: 32, position: 1 },
                    { id: 31, position: 0 },
                ],
            });
    };
    const result = await saveRouteRecord({
        fetcher,
        mapCode: "terres_neutres",
        existingId: 13,
        payload: {
            ...payload,
            etapes: [
                { id: 31, x: 2, y: 3 },
                { id: 32, x: 5, y: 7 },
            ],
        },
    });

    assert.equal(calls[1].url, "/api/trajets/13");
    assert.equal(calls[1].options.method, "PUT");
    assert.deepEqual(
        JSON.parse(calls[1].options.body).etapes.map((step) => step.id),
        [31, 32],
    );
    assert.deepEqual(result.orderedSteps.map((step) => step.id), [31, 32]);
});

await test("surfaces network errors during map retrieval", async () => {
    await assert.rejects(
        saveRouteRecord({
            fetcher: async () => {
                throw new Error("offline");
            },
            mapCode: "terres_neutres",
            existingId: null,
            payload,
        }),
        /Connexion impossible.*offline/,
    );
});

await test("marks a lost create response as outcome unknown", async () => {
    let requestCount = 0;
    await assert.rejects(
        saveRouteRecord({
            fetcher: async (url) => {
                requestCount += 1;
                if (url.startsWith("/api/admin/cartes/")) {
                    return jsonResponse({ id: 4, code: "terres_neutres" });
                }
                throw new Error("connection lost");
            },
            mapCode: "terres_neutres",
            existingId: null,
            payload,
        }),
        (error) => {
            assert.match(error.message, /interrompue pendant l’enregistrement/);
            assert.equal(error.outcomeUnknown, true);
            return true;
        },
    );
    assert.equal(requestCount, 2);
});

await test("rejects malformed success JSON and preserves a returned route ID", async () => {
    await assert.rejects(
        saveRouteRecord({
            fetcher: async (url) => (
                url.startsWith("/api/admin/cartes/")
                    ? jsonResponse({ id: 4, code: "terres_neutres" })
                    : jsonResponse({ id: 13, etapes: [{ id: 31, position: 0 }] })
            ),
            mapCode: "terres_neutres",
            existingId: null,
            payload,
        }),
        (error) => {
            assert.match(error.message, /identifiants attendus/);
            assert.equal(error.routeId, 13);
            assert.equal(error.outcomeUnknown, true);
            return true;
        },
    );
});

await test("reports a non-JSON HTTP error response", async () => {
    await assert.rejects(
        saveRouteRecord({
            fetcher: async (url) => (
                url.startsWith("/api/admin/cartes/")
                    ? jsonResponse({ id: 4, code: "terres_neutres" })
                    : {
                        ok: false,
                        status: 503,
                        async json() {
                            throw new Error("not JSON");
                        },
                    }
            ),
            mapCode: "terres_neutres",
            existingId: null,
            payload,
        }),
        /HTTP 503/,
    );
});
