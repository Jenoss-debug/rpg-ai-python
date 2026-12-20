const section = document.querySelector("[data-mission-trajet]");

if (section) {
    const picker = section.querySelector("[data-trajet-picker]");
    const showPicker = section.querySelector("[data-show-trajet-picker]");
    const hidePicker = section.querySelector("[data-hide-trajet-picker]");
    const status = section.querySelector("[data-trajet-status]");
    const refreshLink = section.querySelector("[data-trajet-refresh]");
    const confirmationDialog = section.querySelector("[data-trajet-confirmation]");
    const confirmAction = section.querySelector("[data-confirm-trajet-action]");
    let pendingConfirmationForm = null;
    if (!confirmationDialog || !confirmAction) {
        throw new Error("La confirmation de détachement du trajet est absente.");
    }

    async function submitAction(form) {
        const submitButtons = Array.from(
            form.querySelectorAll("button[type='submit']")
        );
        submitButtons.forEach((button) => {
            button.disabled = true;
        });
        refreshLink.hidden = true;
        status.dataset.state = "pending";
        status.textContent = "Mise à jour du trajet…";

        try {
            const response = await fetch(form.action, {
                method: "POST",
                credentials: "same-origin",
                headers: { Accept: "text/html" },
                body: new FormData(form)
            });
            if (!response.ok) {
                let message = `La demande a échoué (HTTP ${response.status}).`;
                try {
                    const body = await response.json();
                    if (typeof body.detail === "string") {
                        message = body.detail;
                    }
                } catch {
                    // Keep the HTTP status when the server does not return JSON.
                }
                const failure = new Error(message);
                failure.status = response.status;
                throw failure;
            }
            window.location.reload();
        } catch (error) {
            status.dataset.state = "error";
            status.textContent = error instanceof Error
                ? error.message
                : "Une erreur inattendue est survenue.";
            refreshLink.hidden = true;
            if (error instanceof Error && error.status === 409) {
                refreshLink.hidden = false;
            }
        } finally {
            submitButtons.forEach((button) => {
                button.disabled = false;
            });
        }
    }

    showPicker?.addEventListener("click", () => {
        picker.hidden = false;
        picker.querySelector("select")?.focus();
    });

    hidePicker?.addEventListener("click", () => {
        picker.hidden = true;
    });

    for (const form of section.querySelectorAll("[data-trajet-action]")) {
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (form.dataset.confirm) {
                pendingConfirmationForm = form;
                confirmationDialog.showModal();
                return;
            }

            if (form.matches("[data-trajet-picker]")) {
                const trajetId = new FormData(form).get("trajet_id");
                if (!trajetId) {
                    status.textContent = "Sélectionnez un trajet brouillon.";
                    return;
                }
                form.action = `/api/trajets/${encodeURIComponent(trajetId)}/rattacher`;
            }

            await submitAction(form);
        });
    }

    confirmAction.addEventListener("click", async () => {
        if (!pendingConfirmationForm) {
            return;
        }
        const form = pendingConfirmationForm;
        pendingConfirmationForm = null;
        confirmationDialog.close();
        await submitAction(form);
    });
}
