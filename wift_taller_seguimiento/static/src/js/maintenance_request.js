/* Formulario de solicitud de mantención: muestra la ciudad para la Región Metropolitana y las
 * direcciones de retiro y devolución solo cuando corresponde traslado (cliente Estándar, Premium
 * o VIP en Santiago). La misma regla se valida en el servidor. */
(function () {
    "use strict";
    function setup(form) {
        var region = form.querySelector("#region_id");
        var city = form.querySelector("#city");
        var cityBox = form.querySelector(".o_wift_city");
        var transfer = form.querySelector(".o_wift_transfer");
        var noTransfer = form.querySelector(".o_wift_no_transfer");
        var same = form.querySelector("#same_return");
        var pickup = form.querySelector("#pickup_address");
        var ret = form.querySelector("#return_address");
        var rm = form.dataset.metropolitana;
        var tierOk = form.dataset.transferTier === "1";
        function show(el, on) { if (el) { el.style.display = on ? "" : "none"; } }
        function refresh() {
            var isRm = region && region.value === rm;
            show(cityBox, isRm);
            var applies = tierOk && isRm && city && city.value === "Santiago";
            show(transfer, applies);
            show(noTransfer, region && region.value && !applies);
            if (pickup) { pickup.required = applies; }
            if (ret) {
                ret.required = applies && !(same && same.checked);
                ret.disabled = !!(same && same.checked);
                if (same && same.checked && pickup) { ret.value = pickup.value; }
            }
        }
        [region, city, same, pickup].forEach(function (el) {
            if (el) { el.addEventListener("change", refresh); el.addEventListener("input", refresh); }
        });
        refresh();
    }
    function init() {
        document.querySelectorAll("form.o_wift_maintenance_form").forEach(setup);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
