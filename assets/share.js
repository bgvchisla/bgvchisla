/* България в числа — копиране на линк за споделяне (Етап 3).
   Работи изцяло локално: без външни заявки и без проследяване. */
(function () {
  "use strict";
  function done(box) {
    var status = box.querySelector(".share-status");
    if (status) status.textContent = "Линкът е копиран.";
  }
  function fallback(url, box) {
    var area = document.createElement("textarea");
    area.value = url;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try { document.execCommand("copy"); done(box); } catch (e) { /* потребителят може да копира адреса ръчно */ }
    document.body.removeChild(area);
  }
  document.querySelectorAll("[data-share-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var url = button.getAttribute("data-share-copy");
      var box = button.closest(".share-box") || document;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { done(box); }, function () { fallback(url, box); });
      } else {
        fallback(url, box);
      }
    });
  });
})();
