// Once in a while the site asks a signed-in user for feedback; the server decides when.
(function () {
  "use strict";
  fetch("/feedback/prompt", { credentials: "same-origin" })
    .then(function (response) { return response.status === 200 ? response.text() : ""; })
    .then(function (html) {
      if (!html) { return; }
      var holder = document.createElement("div");
      holder.innerHTML = html;
      var box = holder.firstElementChild;
      var form = box.querySelector("form");
      var error = box.querySelector(".error");
      box.querySelector("[data-close]").onclick = function () { box.remove(); };
      form.onsubmit = function (event) {
        event.preventDefault();
        fetch(form.action, { method: "POST", body: new URLSearchParams(new FormData(form)), credentials: "same-origin" })
          .then(function (response) {
            if (response.status === 204) {
              box.textContent = "Спасибо за отзыв!";
              setTimeout(function () { box.remove(); }, 3000);
              return;
            }
            return response.text().then(function (message) {
              error.textContent = message || "Не удалось отправить, попробуйте позже.";
              error.hidden = false;
            });
          })
          .catch(function () {
            error.textContent = "Не удалось отправить, попробуйте позже.";
            error.hidden = false;
          });
      };
      document.body.append(box);
    })
    .catch(function () { /* the question is not important */ });
})();
