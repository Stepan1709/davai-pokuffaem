// Hints for the product field: names come from the server as the author types.
(function () {
  var list = document.getElementById("products");
  var timer = null;
  document.addEventListener("input", function (event) {
    var field = event.target;
    if (!field.classList || !field.classList.contains("product") || field.value.length < 2) {
      return;
    }
    clearTimeout(timer);
    timer = setTimeout(function () {
      fetch("/ingredients/search?q=" + encodeURIComponent(field.value), { credentials: "same-origin" })
        .then(function (response) { return response.ok ? response.json() : []; })
        .then(function (names) {
          list.replaceChildren.apply(list, names.map(function (name) {
            var option = document.createElement("option");
            option.value = name;
            return option;
          }));
        })
        .catch(function () {});
    }, 200);
  });
})();

// Offer a replacement when the chosen product is an allergen or breaks a diet.
(function () {
  document.addEventListener("change", function (event) {
    var field = event.target;
    if (!field.classList || !field.classList.contains("product") || !field.id.startsWith("ing_name_")) {
      return;
    }
    var box = field.closest("fieldset").querySelector(".subs");
    if (!box) { return; }
    fetch("/my/recipes/conflicts?name=" + encodeURIComponent(field.value), { credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (kinds) {
        box.hidden = kinds.length === 0 && !box.querySelector("input[name$=_name]:not([value=''])");
        box.querySelectorAll(".sub").forEach(function (item) {
          item.hidden = kinds.indexOf(item.dataset.kind) < 0;
        });
      })
      .catch(function () {});
  });
})();
