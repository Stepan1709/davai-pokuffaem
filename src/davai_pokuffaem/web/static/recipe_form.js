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
