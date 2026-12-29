(() => {
    const toast = document.querySelector("[data-announcement-share-toast]");
    const buttons = document.querySelectorAll("[data-share-url]");

    if (!(toast instanceof HTMLElement) || buttons.length === 0) {
        return;
    }

    let toastTimer = 0;

    const showToast = (message, state) => {
        toast.textContent = message;
        toast.dataset.state = state;
        toast.classList.add("is-visible");
        window.clearTimeout(toastTimer);
        toastTimer = window.setTimeout(() => {
            toast.classList.remove("is-visible");
        }, 2600);
    };

    const copyText = async (text) => {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            try {
                await navigator.clipboard.writeText(text);
                return true;
            } catch {
                // Fall back to the selection-based copy for browsers denying clipboard access.
            }
        }

        const input = document.createElement("textarea");
        input.value = text;
        input.setAttribute("readonly", "");
        input.style.position = "fixed";
        input.style.opacity = "0";
        document.body.append(input);
        input.select();
        const copied = document.execCommand("copy");
        input.remove();
        return copied;
    };

    buttons.forEach((button) => {
        button.addEventListener("click", async () => {
            const shareUrl = new URL(button.dataset.shareUrl, window.location.href).href;
            button.disabled = true;
            try {
                const copied = await copyText(shareUrl);
                if (!copied) {
                    throw new Error("Le presse-papiers n’est pas disponible.");
                }
                showToast("Lien copié dans le presse-papiers.", "success");
            } catch {
                showToast("Impossible de copier le lien. Copiez l’adresse de la page manuellement.", "error");
            } finally {
                button.disabled = false;
            }
        });
    });
})();
