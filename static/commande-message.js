(() => {
    const opener = document.querySelector("[data-client-message-open]");
    const dialog = document.getElementById("client-message-dialog");

    if (!opener || !(dialog instanceof HTMLDialogElement)) {
        return;
    }

    const closeButton = dialog.querySelector("[data-client-message-close]");
    const messageText = dialog.querySelector("[data-client-message-text]");
    const errorMessage = dialog.querySelector("[data-client-message-error]");
    const copyButton = dialog.querySelector("[data-client-message-copy]");
    const copyStatus = dialog.querySelector("[data-client-message-status]");

    opener.addEventListener("click", () => {
        const values = opener.dataset;
        const missing = [];

        if (!/^MR-[A-Z0-9]{8}$/.test((values.reference || "").trim())) {
            missing.push("une référence de commande valide");
        }
        if (!(values.item || "").trim()) {
            missing.push("le nom de l’article");
        }
        if (values.itemPrice === undefined || values.itemPrice === "") {
            missing.push("le prix de l’article");
        }
        if (values.deliveryFee === undefined || values.deliveryFee === "") {
            missing.push("les frais de livraison");
        }
        if (!(values.deliveryDelay || "").trim()) {
            missing.push("le délai de livraison estimé");
        }
        if (!(values.courierName || "").trim()) {
            missing.push("le nom du coursier affecté");
        }
        if (!(values.courierId || "").trim()) {
            missing.push("le matricule du coursier affecté");
        }

        copyStatus.textContent = "";
        copyStatus.dataset.state = "";
        messageText.value = "";
        errorMessage.hidden = missing.length === 0;
        errorMessage.textContent = missing.length
            ? `Message non généré : renseignez ${missing.join(", ")}.`
            : "";
        copyButton.disabled = missing.length > 0;

        if (missing.length === 0) {
            const reference = values.reference.trim();
            const matricule = values.courierId.trim();
            const trackingUrl = (
                "https://medieval-relais.onrender.com/suivi-commande?ref="
                + encodeURIComponent(reference)
            );
            const courierUrl = (
                "https://www.angemoniaque.com/event?personnage="
                + encodeURIComponent(matricule)
            );
            messageText.value = [
                "**Cher client,**",
                "",
                "Nous vous remercions pour votre patience.",
                "",
                "Nous avons le plaisir de vous informer que nous sommes désormais en mesure de prendre en charge votre commande !",
                "",
                `**Référence de commande Médiéval Relais : ${reference}**`,
                "",
                `- Article : **${values.item} — ${values.itemPrice} PO**`,
                `- Frais de livraison : **${values.deliveryFee} PO**`,
                `- Délai de livraison estimé : **${values.deliveryDelay}**`,
                `**Votre coursier attitré :** [${values.courierName} [${matricule}]](${courierUrl})`,
                "",
                "Notre coursier se tient actuellement à proximité de la boutique et reste dans l'attente de votre validation pour procéder à l'achat de votre article.",
                "",
                "Pour confirmer votre commande et lancer la livraison, nous vous invitons à consulter votre devis puis à cliquer sur **« Accepter et signer le devis »** depuis votre page de suivi :",
                "",
                `[Consulter mon devis et l'accepter](${trackingUrl})`,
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
                "[https://medieval-relais.onrender.com/](https://medieval-relais.onrender.com/)"
            ].join("\n");
        }

        dialog.showModal();
        closeButton.focus();
    });

    closeButton.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });

    copyButton.addEventListener("click", async () => {
        try {
            if (!navigator.clipboard || !navigator.clipboard.writeText) {
                throw new Error("Le presse-papiers n’est pas disponible.");
            }
            await navigator.clipboard.writeText(messageText.value);
            copyStatus.textContent = "Message copié !";
            copyStatus.dataset.state = "success";
        } catch (error) {
            copyStatus.textContent = (
                "La copie a échoué. Sélectionnez le texte ci-dessus et copiez-le manuellement."
            );
            copyStatus.dataset.state = "error";
            messageText.focus();
            messageText.select();
        }
    });
})();
