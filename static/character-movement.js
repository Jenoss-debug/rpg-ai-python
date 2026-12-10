function getRequiredElement(panel, selector) {
    const element = panel.querySelector(selector);
    if (!element) {
        throw new Error(`The character movement panel is missing ${selector}.`);
    }
    return element;
}

export function createCharacterMovement(
    panel,
    { getCurrentMapCode, getCharactersByCell, onCharacterMoved }
) {
    if (!(panel instanceof HTMLElement)) {
        throw new TypeError("A character movement panel is required.");
    }

    const status = getRequiredElement(panel, "#character-movement-status");
    const canMove = panel.dataset.canMove === "true";
    const openButton = canMove
        ? getRequiredElement(panel, "#character-movement-open")
        : null;
    const menu = canMove
        ? getRequiredElement(panel, "#character-movement-menu")
        : null;
    const title = canMove
        ? getRequiredElement(panel, "#character-movement-title")
        : null;
    const closeButton = canMove
        ? getRequiredElement(panel, "#character-movement-close")
        : null;
    const form = canMove
        ? getRequiredElement(panel, "#character-movement-form")
        : null;
    const xInput = canMove
        ? getRequiredElement(panel, "#character-movement-x")
        : null;
    const yInput = canMove
        ? getRequiredElement(panel, "#character-movement-y")
        : null;
    const planSelect = canMove
        ? getRequiredElement(panel, "#character-movement-plan")
        : null;
    const submitButton = canMove
        ? form.querySelector('button[type="submit"]')
        : null;
    if (canMove && !submitButton) {
        throw new Error("The character movement form is missing its submit button.");
    }

    let selectedCharacter = null;
    let menuOpen = false;
    let enabled = true;
    let saving = false;

    function setStatus(message, state = "") {
        status.textContent = message;
        status.dataset.state = state;
    }

    function selectedPlanOption() {
        return Array.from(planSelect.options).find(
            (option) => option.value === planSelect.value
        );
    }

    function updatePlanBounds() {
        const option = selectedPlanOption();
        if (!option) {
            return null;
        }

        const width = Number(option.dataset.width);
        const height = Number(option.dataset.height);
        xInput.max = String(width - 1);
        yInput.max = String(height - 1);
        return { width, height };
    }

    function updateControls() {
        panel.hidden = !selectedCharacter || !enabled;
        if (!canMove) {
            return;
        }

        openButton.hidden = menuOpen;
        openButton.setAttribute("aria-expanded", String(menuOpen));
        menu.hidden = !menuOpen;
        closeButton.disabled = saving;
        xInput.disabled = saving || !selectedCharacter;
        yInput.disabled = saving || !selectedCharacter;
        planSelect.disabled = saving || !selectedCharacter;
        submitButton.disabled = saving || !selectedCharacter;
    }

    function setSelectedCharacter(character) {
        const nextCharacter = character ?? null;
        selectedCharacter = nextCharacter;

        if (canMove && selectedCharacter) {
            title.textContent = (
                `Déplacer un personnage : ${selectedCharacter.nom} `
                + `[${selectedCharacter.matricule}]`
            );
            xInput.value = String(selectedCharacter.x);
            yInput.value = String(selectedCharacter.y);
            const plan = selectedCharacter.plan ?? getCurrentMapCode();
            if (Array.from(planSelect.options).some(
                (option) => option.value === plan
            )) {
                planSelect.value = plan;
            }
            updatePlanBounds();
            setStatus("");
        } else if (selectedCharacter) {
            status.textContent = (
                `${selectedCharacter.nom} [${selectedCharacter.matricule}] — `
                + "Le déplacement est réservé aux administrateurs."
            );
            status.dataset.state = "";
        } else {
            menuOpen = false;
            setStatus("");
        }
        updateControls();
    }

    function isOccupiedByAnotherCharacter(character, x, y, plan) {
        if (plan !== getCurrentMapCode()) {
            return false;
        }
        const occupant = getCharactersByCell().get(`${x};${y}`);
        return occupant && occupant.id !== character.id;
    }

    async function savePosition(character, x, y, plan) {
        if (!canMove || !enabled || !character || saving) {
            return false;
        }
        if (isOccupiedByAnotherCharacter(character, x, y, plan)) {
            setStatus(
                "Cette case est déjà occupée. Choisissez une case libre.",
                "error"
            );
            return false;
        }

        const originalCharacter = { ...character };
        const isCurrentSelection = () => (
            selectedCharacter?.id === character.id
        );
        saving = true;
        setStatus("Enregistrement du déplacement…", "pending");
        updateControls();
        try {
            let data;
            try {
                const response = await fetch(
                    `/api/personnages/${encodeURIComponent(character.id)}/position`,
                    {
                        method: "PATCH",
                        credentials: "same-origin",
                        headers: {
                            Accept: "application/json",
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify({ x, y, plan })
                    }
                );
                data = await response.json();
                if (!response.ok) {
                    throw new Error(
                        typeof data.detail === "string"
                            ? data.detail
                            : `Erreur HTTP ${response.status}.`
                    );
                }
                if (
                    data.id !== character.id
                    || data.x !== x
                    || data.y !== y
                    || data.plan !== plan
                ) {
                    throw new Error(
                        "La réponse du serveur ne confirme pas le déplacement."
                    );
                }
            } catch (error) {
                if (isCurrentSelection()) {
                    const detail = error instanceof Error
                        ? error.message
                        : "Erreur inconnue.";
                    setStatus(`Échec du déplacement : ${detail}`, "error");
                }
                return false;
            }

            const movedCharacter = { ...originalCharacter, ...data };
            if (isCurrentSelection()) {
                selectedCharacter = movedCharacter;
                menuOpen = false;
                xInput.value = String(movedCharacter.x);
                yInput.value = String(movedCharacter.y);
                planSelect.value = movedCharacter.plan;
                updatePlanBounds();
                updateControls();
            }
            onCharacterMoved(movedCharacter, originalCharacter);
            if (isCurrentSelection()) {
                setStatus("Déplacement enregistré.", "success");
            }
            return true;
        } finally {
            saving = false;
            updateControls();
        }
    }

    if (canMove) {
        openButton.addEventListener("click", () => {
            if (!selectedCharacter || !enabled || saving) {
                return;
            }
            menuOpen = true;
            setStatus("");
            updateControls();
        });
        closeButton.addEventListener("click", () => {
            if (saving) {
                return;
            }
            menuOpen = false;
            setStatus("");
            updateControls();
        });
        planSelect.addEventListener("change", updatePlanBounds);
        form.addEventListener("submit", (event) => {
            event.preventDefault();
            if (!selectedCharacter || !menuOpen) {
                return;
            }

            const dimensions = updatePlanBounds();
            const x = Number(xInput.value);
            const y = Number(yInput.value);
            const plan = planSelect.value;
            if (
                !xInput.value.trim()
                || !yInput.value.trim()
                || !dimensions
                || !Number.isInteger(dimensions.width)
                || !Number.isInteger(dimensions.height)
                || !Number.isInteger(x)
                || !Number.isInteger(y)
                || x < 0
                || y < 0
                || x >= dimensions.width
                || y >= dimensions.height
            ) {
                setStatus(
                    "Saisissez des coordonnées entières valides pour ce plan.",
                    "error"
                );
                return;
            }
            void savePosition(selectedCharacter, x, y, plan);
        });
    }

    updateControls();

    function handleDestinationClick(cell) {
        if (!menuOpen || !enabled || !canMove) {
            return false;
        }
        if (!cell) {
            setStatus("Cliquez sur une case de la carte.", "pending");
            return true;
        }

        const plan = getCurrentMapCode();
        if (
            (selectedCharacter.plan ?? plan) === plan
            && selectedCharacter.x === cell.x
            && selectedCharacter.y === cell.y
        ) {
            setStatus(
                "La case actuelle est occupée. Cliquez sur une autre case libre.",
                "error"
            );
            return true;
        }
        if (isOccupiedByAnotherCharacter(selectedCharacter, cell.x, cell.y, plan)) {
            setStatus(
                "Cette case est déjà occupée. Choisissez une case libre.",
                "error"
            );
            return true;
        }
        void savePosition(selectedCharacter, cell.x, cell.y, plan);
        return true;
    }

    return {
        setSelectedCharacter,
        isSaving() {
            return saving;
        },
        setEnabled(nextEnabled) {
            enabled = Boolean(nextEnabled);
            if (!enabled) {
                menuOpen = false;
            }
            updateControls();
        },
        handleDestinationClick
    };
}
