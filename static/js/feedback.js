/* Tester feedback pop-up: opens from the floating button and sends without leaving the page,
   so a half-filled registration form is not lost. Without JavaScript the button opens a plain page. */
(function () {
  "use strict";
  var dialog = document.getElementById("feedback-dialog");
  var opener = document.querySelector("[data-feedback-open]");
  if (!dialog || !opener || typeof dialog.showModal !== "function" || !window.fetch) return;

  var form = document.getElementById("feedback-form");
  var thanks = document.getElementById("fb-thanks");
  var status = document.getElementById("fb-status");
  var message = form.querySelector("textarea[name=message]");
  var submit = form.querySelector("button[type=submit]");

  function showForm() {
    form.hidden = false;
    thanks.hidden = true;
    status.textContent = "";
    message.focus();
  }

  opener.addEventListener("click", function (event) {
    event.preventDefault();
    dialog.showModal();
    showForm();
  });
  dialog.querySelectorAll("[data-feedback-close]").forEach(function (button) {
    button.addEventListener("click", function () { dialog.close(); });
  });
  dialog.querySelector("[data-feedback-more]").addEventListener("click", showForm);
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) dialog.close();  // click on the dimmed background
  });
  dialog.addEventListener("close", function () { opener.focus(); });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!message.value.trim()) {
      status.textContent = dialog.dataset.errorGeneric;
      message.focus();
      return;
    }
    form.elements.title.value = document.title;
    submit.disabled = true;
    status.textContent = "";
    fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { Accept: "application/json" },
      credentials: "same-origin"
    }).then(function (response) {
      return response.json().then(function (data) { return { ok: response.ok && data.ok, data: data }; });
    }).then(function (result) {
      if (result.ok) {
        form.reset();
        form.hidden = true;
        thanks.hidden = false;
        thanks.focus();
        return;
      }
      var errors = result.data.errors || {};
      var first = Object.keys(errors)[0];
      status.textContent = result.data.error || (first && errors[first][0]) || dialog.dataset.errorGeneric;
    }).catch(function () {
      status.textContent = dialog.dataset.errorNetwork;
    }).then(function () {
      submit.disabled = false;
    });
  });
})();
