import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const cases = [];
function test(name, run) {
    cases.push({ name, run });
}

class FakeElement {
    constructor(dataset = {}) {
        this.dataset = dataset;
        this.listeners = new Map();
        this.value = "";
        this.textContent = "";
        this.hidden = false;
        this.disabled = false;
        this.selected = false;
        this.focused = false;
    }

    addEventListener(name, callback) {
        this.listeners.set(name, callback);
    }

    async click(event = {}) {
        return this.listeners.get("click")?.({ target: this, ...event });
    }

    focus() {
        this.focused = true;
    }

    select() {
        this.selected = true;
    }
}

class FakeDialog extends FakeElement {
    showModal() {
        this.open = true;
    }

    close() {
        this.open = false;
    }

    querySelector(selector) {
        return this.elements.get(selector);
    }
}

const source = await readFile(
    new URL("../static/commande-message.js", import.meta.url),
    "utf8",
);

function createDialog(data = {}, writeClipboardText = async () => {}) {
    const opener = new FakeElement(data);
    const dialog = new FakeDialog();
    const elements = new Map([
        ["[data-client-message-close]", new FakeElement()],
        ["[data-client-message-text]", new FakeElement()],
        ["[data-client-message-error]", new FakeElement()],
        ["[data-client-message-copy]", new FakeElement()],
        ["[data-client-message-status]", new FakeElement()],
    ]);
    dialog.elements = elements;

    const context = vm.createContext({
        document: {
            querySelector: () => opener,
            getElementById: () => dialog,
        },
        HTMLDialogElement: FakeDialog,
        navigator: {
            clipboard: {
                writeText: writeClipboardText,
            },
        },
        encodeURIComponent,
    });
    vm.runInContext(source, context);

    return {
        opener,
        dialog,
        error: elements.get("[data-client-message-error]"),
        message: elements.get("[data-client-message-text]"),
        copy: elements.get("[data-client-message-copy]"),
        status: elements.get("[data-client-message-status]"),
    };
}

const completeOrder = {
    reference: "MR-ABC123XY",
    item: "Épée ancienne",
    itemPrice: "125",
    deliveryFee: "17",
    deliveryDelay: "2 jours",
    courierName: "Éléonore",
    courierId: "A/B123",
};

test("generates the exact message and percent-encodes both links", async () => {
    const { opener, message, copy, dialog } = createDialog(completeOrder);
    await opener.click();

    assert.equal(dialog.open, true);
    assert.equal(copy.disabled, false);
    assert.equal(message.value, [
        "**Cher client,**",
        "",
        "Nous vous remercions pour votre patience.",
        "",
        "Nous avons le plaisir de vous informer que nous sommes désormais en mesure de prendre en charge votre commande !",
        "",
        "**Référence de commande Médiéval Relais : MR-ABC123XY**",
        "",
        "- Article : **Épée ancienne — 125 PO**",
        "- Frais de livraison : **17 PO**",
        "- Délai de livraison estimé : **2 jours**",
        "**Votre coursier attitré :** [Éléonore [A/B123]](https://www.angemoniaque.com/event?personnage=A%2FB123)",
        "",
        "Notre coursier se tient actuellement à proximité de la boutique et reste dans l'attente de votre validation pour procéder à l'achat de votre article.",
        "",
        "Pour confirmer votre commande et lancer la livraison, nous vous invitons à consulter votre devis puis à cliquer sur **« Accepter et signer le devis »** depuis votre page de suivi :",
        "",
        "[Consulter mon devis et l'accepter](https://medieval-relais.onrender.com/suivi-commande?ref=MR-ABC123XY)",
        "",
        "**🗺️ Nouveauté chez Médiéval Relais !**",
        "",
        "Vous pouvez désormais suivre le parcours de votre coursier directement sur une carte depuis votre page de suivi de commande !",
        "",
        "Vous pourrez ainsi visualiser son itinéraire et suivre les différentes étapes de sa livraison.",
        "",
        "Nous vous remercions de votre confiance et vous souhaitons une excellente réception de votre commande !",
        "",
        "**Cordialement,**",
        "",
        "Les équipes de Médiéval Relais",
        "",
        "[https://medieval-relais.onrender.com/](https://medieval-relais.onrender.com/)",
    ].join("\n"));
});

test("does not produce or allow copying a message when required data is missing", async () => {
    const { opener, error, message, copy, dialog } = createDialog({
        ...completeOrder,
        deliveryDelay: "",
        courierId: "",
    });
    await opener.click();

    assert.equal(dialog.open, true);
    assert.equal(message.value, "");
    assert.equal(copy.disabled, true);
    assert.equal(error.hidden, false);
    assert.match(error.textContent, /délai de livraison estimé/);
    assert.match(error.textContent, /matricule du coursier affecté/);
});

test("copies the exact text and confirms success", async () => {
    let copiedText;
    const { opener, copy, message, status } = createDialog(
        completeOrder,
        async (value) => {
            copiedText = value;
        },
    );
    await opener.click();
    await copy.click();

    assert.equal(copiedText, message.value);
    assert.equal(status.textContent, "Message copié !");
});

test("reports clipboard failures and selects the message for manual copying", async () => {
    const { opener, copy, message, status } = createDialog(
        completeOrder,
        async () => {
            throw new Error("clipboard unavailable");
        },
    );
    await opener.click();
    await copy.click();

    assert.match(status.textContent, /La copie a échoué/);
    assert.equal(message.focused, true);
    assert.equal(message.selected, true);
});

for (const { name, run } of cases) {
    await run();
    console.log(`ok - ${name}`);
}
console.log(`Passed ${cases.length} message-generation tests.`);
