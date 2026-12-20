import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

class Element {
    constructor() {
        this.dataset = {};
        this.hidden = true;
        this.disabled = false;
        this.listeners = new Map();
        this.textContent = "";
    }

    addEventListener(type, listener) {
        this.listeners.set(type, listener);
    }

    querySelector(selector) {
        return this.childrenBySelector?.[selector] ?? null;
    }

    querySelectorAll(selector) {
        return selector === "[data-trajet-action]" ? this.forms ?? [] : [];
    }

    matches(selector) {
        return selector === "[data-trajet-picker]" && this.isPicker;
    }

    showModal() {
        this.open = true;
    }

    close() {
        this.open = false;
    }
}

class FormDataMock {
    constructor(form) {
        this.form = form;
    }

    get(key) {
        return this.form.values[key] ?? null;
    }
}

function createRuntime(response) {
    const section = new Element();
    const picker = new Element();
    const select = new Element();
    let focused = false;
    select.focus = () => {
        focused = true;
    };
    picker.querySelector = () => select;
    picker.hidden = true;
    picker.isPicker = true;
    picker.values = {
        trajet_id: "13",
        mission_id: "7",
        retour_mission_id: "7",
    };
    picker.dataset = {};
    picker.action = "/trajets";
    picker.method = "POST";
    const submit = new Element();
    submit.type = "submit";
    picker.querySelectorAll = () => [submit];

    const show = new Element();
    const hide = new Element();
    const status = new Element();
    const refresh = new Element();
    const confirmationDialog = new Element();
    const confirmAction = new Element();
    refresh.hidden = true;
    section.childrenBySelector = {
        "[data-trajet-picker]": picker,
        "[data-show-trajet-picker]": show,
        "[data-hide-trajet-picker]": hide,
        "[data-trajet-status]": status,
        "[data-trajet-refresh]": refresh,
        "[data-trajet-confirmation]": confirmationDialog,
        "[data-confirm-trajet-action]": confirmAction,
    };
    const fetchCalls = [];
    let reloads = 0;
    const context = vm.createContext({
        document: { querySelector: () => section },
        window: {
            confirm: () => {
                throw new Error("Une confirmation native ne doit pas être appelée.");
            },
            location: { reload: () => { reloads += 1; } },
        },
        FormData: FormDataMock,
        fetch: async (url, options) => {
            fetchCalls.push({ url, options });
            return response;
        },
        Error,
    });

    return {
        context,
        section,
        picker,
        show,
        hide,
        status,
        refresh,
        confirmationDialog,
        confirmAction,
        fetchCalls,
        get focused() { return focused; },
        get reloads() { return reloads; },
    };
}

const source = await readFile(
    new URL("../static/mission-trajet.js", import.meta.url),
    "utf8",
);

const successRuntime = createRuntime({ ok: true });
successRuntime.section.forms = [successRuntime.picker];
vm.runInContext(source, successRuntime.context);
successRuntime.show.listeners.get("click")();
assert.equal(successRuntime.picker.hidden, false);
assert.equal(successRuntime.focused, true);
await successRuntime.picker.listeners.get("submit")({
    preventDefault() {},
});
assert.equal(
    successRuntime.fetchCalls[0].url,
    "/api/trajets/13/rattacher",
);
assert.equal(successRuntime.fetchCalls[0].options.body.get("mission_id"), "7");
assert.equal(successRuntime.fetchCalls[0].options.body.get("trajet_id"), "13");
assert.equal(successRuntime.reloads, 1);

const conflictRuntime = createRuntime({
    ok: false,
    status: 409,
    async json() {
        return { detail: "Ce trajet est déjà rattaché à une mission." };
    },
});
conflictRuntime.section.forms = [conflictRuntime.picker];
vm.runInContext(source, conflictRuntime.context);
await conflictRuntime.picker.listeners.get("submit")({
    preventDefault() {},
});
assert.equal(
    conflictRuntime.status.textContent,
    "Ce trajet est déjà rattaché à une mission.",
);
assert.equal(conflictRuntime.refresh.hidden, false);

const cancelledRuntime = createRuntime({ ok: true });
const detachForm = new Element();
detachForm.dataset.confirm = "Détacher ce trajet de la mission ? Le trajet et ses étapes seront conservés, mais les associations avec les commandes seront supprimées.";
detachForm.action = "/api/trajets/13/detacher?retour_mission_id=7";
detachForm.querySelectorAll = () => [];
cancelledRuntime.section.forms = [detachForm];
vm.runInContext(source, cancelledRuntime.context);
await detachForm.listeners.get("submit")({ preventDefault() {} });
assert.equal(cancelledRuntime.fetchCalls.length, 0);
assert.equal(cancelledRuntime.confirmationDialog.open, true);
cancelledRuntime.confirmationDialog.close();
assert.equal(cancelledRuntime.fetchCalls.length, 0);

const confirmedRuntime = createRuntime({ ok: true });
const confirmedDetachForm = new Element();
confirmedDetachForm.dataset.confirm = detachForm.dataset.confirm;
confirmedDetachForm.action = detachForm.action;
confirmedDetachForm.querySelectorAll = () => [];
confirmedRuntime.section.forms = [confirmedDetachForm];
vm.runInContext(source, confirmedRuntime.context);
await confirmedDetachForm.listeners.get("submit")({ preventDefault() {} });
assert.equal(confirmedRuntime.fetchCalls.length, 0);
await confirmedRuntime.confirmAction.listeners.get("click")();
assert.equal(confirmedRuntime.fetchCalls[0].url, detachForm.action);
assert.equal(confirmedRuntime.confirmationDialog.open, false);
assert.equal(confirmedRuntime.reloads, 1);

console.log("Mission route picker and conflict handling tests passed.");
