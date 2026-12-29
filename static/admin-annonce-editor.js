(() => {
    const root = document.querySelector("[data-announcement-editor]");
    if (!root) {
        return;
    }

    const editor = root.querySelector("[contenteditable='true']");
    const descriptionField = root.querySelector("textarea[name='description']");
    const colorPicker = root.querySelector("[data-text-color]");
    const colorSwatch = root.querySelector("[data-color-swatch]");
    const newTabCheckbox = root.querySelector("[data-link-new-tab]");
    const form = root.closest("form");
    if (
        !(editor instanceof HTMLElement)
        || !(descriptionField instanceof HTMLTextAreaElement)
        || !(colorPicker instanceof HTMLInputElement)
        || !(colorSwatch instanceof HTMLElement)
        || !(newTabCheckbox instanceof HTMLInputElement)
        || !(form instanceof HTMLFormElement)
    ) {
        return;
    }

    let savedRange = null;
    const colorHexPattern = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;

    function saveSelection() {
        const selection = window.getSelection();
        if (
            selection
            && selection.rangeCount > 0
            && selection.anchorNode
            && editor.contains(selection.anchorNode)
        ) {
            savedRange = selection.getRangeAt(0).cloneRange();
        }
    }

    function restoreSelection() {
        editor.focus();
        if (!savedRange) {
            return;
        }
        const selection = window.getSelection();
        if (!selection) {
            return;
        }
        selection.removeAllRanges();
        selection.addRange(savedRange);
    }

    function selectedAnchor() {
        const selection = window.getSelection();
        if (!selection || selection.rangeCount === 0) {
            return null;
        }
        const range = selection.getRangeAt(0);
        const nodes = [
            selection.anchorNode,
            selection.focusNode,
            range.commonAncestorContainer,
        ];
        for (const selectedNode of nodes) {
            let element = selectedNode;
            if (element && element.nodeType === Node.TEXT_NODE) {
                element = element.parentElement;
            }
            if (element instanceof Element) {
                const anchor = element.closest("a");
                if (anchor && editor.contains(anchor)) {
                    return anchor;
                }
            }
        }
        return null;
    }

    function syncDescription() {
        editor.querySelectorAll("font[color]").forEach((font) => {
            const color = font.getAttribute("color");
            if (!color || !colorHexPattern.test(color)) {
                return;
            }
            const span = document.createElement("span");
            span.style.color = color;
            while (font.firstChild) {
                span.appendChild(font.firstChild);
            }
            font.replaceWith(span);
        });
        descriptionField.value = editor.innerHTML;
    }

    function syncColorSwatch() {
        colorSwatch.style.backgroundColor = colorPicker.value;
    }

    root.addEventListener("mousedown", (event) => {
        const target = event.target;
        if (
            target instanceof Element
            && target.closest("button[data-command], button[data-action]")
        ) {
            saveSelection();
            event.preventDefault();
        }
    });

    root.querySelectorAll("button[data-command]").forEach((button) => {
        button.addEventListener("click", () => {
            restoreSelection();
            document.execCommand(button.dataset.command, false);
            syncDescription();
            saveSelection();
        });
    });

    colorPicker.addEventListener("pointerdown", saveSelection);
    colorPicker.addEventListener("input", syncColorSwatch);
    colorPicker.addEventListener("change", () => {
        restoreSelection();
        document.execCommand("foreColor", false, colorPicker.value);
        syncColorSwatch();
        syncDescription();
        saveSelection();
    });

    root.querySelector("[data-action='link']").addEventListener("click", () => {
        restoreSelection();
        const anchor = selectedAnchor();
        const selection = window.getSelection();
        if (!anchor && (!selection || selection.isCollapsed)) {
            window.alert("Sélectionnez le texte à transformer en lien.");
            return;
        }

        const saisie = window.prompt(
            "Adresse du lien (HTTP ou HTTPS)",
            anchor ? anchor.getAttribute("href") : "https://",
        );
        if (saisie === null) {
            return;
        }

        let url;
        try {
            url = new URL(saisie.trim());
        } catch {
            window.alert("Saisissez une URL HTTP ou HTTPS valide.");
            return;
        }
        if (url.protocol !== "http:" && url.protocol !== "https:") {
            window.alert("Seules les URL HTTP et HTTPS sont autorisées.");
            return;
        }

        if (anchor) {
            anchor.setAttribute("href", url.href);
        } else {
            document.execCommand("createLink", false, url.href);
        }
        const updatedAnchor = selectedAnchor();
        if (updatedAnchor && newTabCheckbox.checked) {
            updatedAnchor.setAttribute("target", "_blank");
        } else if (updatedAnchor) {
            updatedAnchor.removeAttribute("target");
        }
        syncDescription();
        saveSelection();
    });

    root.querySelector("[data-action='unlink']").addEventListener("click", () => {
        restoreSelection();
        const anchor = selectedAnchor();
        if (anchor) {
            anchor.replaceWith(...anchor.childNodes);
        } else {
            document.execCommand("unlink", false);
        }
        syncDescription();
        saveSelection();
    });

    editor.addEventListener("keyup", saveSelection);
    editor.addEventListener("mouseup", saveSelection);
    editor.addEventListener("input", syncDescription);
    document.addEventListener("selectionchange", saveSelection);
    form.addEventListener("submit", syncDescription);
    syncColorSwatch();
    syncDescription();
})();
