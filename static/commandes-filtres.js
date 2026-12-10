const orderFilterForm = document.getElementById("order-filter-form");
const orderFilters = document.querySelectorAll("select[data-order-filter]");

if (!(orderFilterForm instanceof HTMLFormElement) || orderFilters.length !== 4) {
    throw new Error("Les contrôles de filtrage des commandes sont absents.");
}

orderFilters.forEach((filter) => {
    filter.addEventListener("change", () => {
        orderFilterForm.elements.namedItem("page_a_traiter").value = "1";
        orderFilterForm.elements.namedItem("page_terminees").value = "1";
        orderFilterForm.requestSubmit();
    });
});
