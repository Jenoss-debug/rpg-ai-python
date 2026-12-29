(() => {
    const openers = document.querySelectorAll("[data-dialog-target]");
    let returnFocusTo = null;
    let previousBodyOverflow = "";
    let previousRootOverflow = "";

    openers.forEach((opener) => {
        const dialog = document.getElementById(opener.dataset.dialogTarget);
        if (!(dialog instanceof HTMLDialogElement)) {
            return;
        }
        const closeButton = dialog.querySelector("[data-dialog-close]");
        if (!(closeButton instanceof HTMLButtonElement)) {
            return;
        }

        opener.addEventListener("click", () => {
            returnFocusTo = opener;
            previousBodyOverflow = document.body.style.overflow;
            previousRootOverflow = document.documentElement.style.overflow;
            document.body.style.overflow = "hidden";
            document.documentElement.style.overflow = "hidden";
            dialog.showModal();
            closeButton.focus();
        });

        closeButton.addEventListener("click", () => dialog.close());
        dialog.addEventListener("cancel", (event) => {
            event.preventDefault();
            dialog.close();
        });
        dialog.addEventListener("click", (event) => {
            if (event.target !== dialog) {
                return;
            }
            const bounds = dialog.getBoundingClientRect();
            const outside = event.clientX < bounds.left || event.clientX > bounds.right
                || event.clientY < bounds.top || event.clientY > bounds.bottom;
            if (outside) {
                dialog.close();
            }
        });
        dialog.addEventListener("close", () => {
            document.body.style.overflow = previousBodyOverflow;
            document.documentElement.style.overflow = previousRootOverflow;
            if (returnFocusTo) {
                returnFocusTo.focus();
                returnFocusTo = null;
            }
        });
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            const openDialog = document.querySelector("dialog[open]");
            if (openDialog instanceof HTMLDialogElement) {
                openDialog.close();
            }
        }
    });
})();
