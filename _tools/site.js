document.addEventListener('click', function (e) {
  var b = e.target.closest('[data-toggle-target]');
  if (!b) return;
  var t = document.getElementById(b.getAttribute('data-toggle-target'));
  if (t) t.classList.toggle('show');
});
