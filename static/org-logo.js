/* The organization logo: the picked picture is shrunk to a 256 px square in the browser and sent with the form. */
(function () {
  var f = document.querySelector('[data-lg-file]'), val = document.querySelector('[data-lg-val]'), prev = document.querySelector('[data-lg-prev]'), clr = document.querySelector('[data-lg-clear]');
  if (!f || !val) { return; }
  function show() { prev.textContent = ''; if (val.value) { var i = document.createElement('img'); i.src = val.value; i.alt = ''; prev.appendChild(i); } }
  clr.addEventListener('click', function () { val.value = ''; f.value = ''; show(); });
  f.addEventListener('change', function () {
    var file = f.files && f.files[0]; if (!file) { return; }
    var rd = new FileReader();
    rd.onerror = function () { window.alert('This picture could not be read.'); };
    rd.onload = function () {
      var img = new Image();
      img.onload = function () {
        var s = 256, c = document.createElement('canvas'); c.width = s; c.height = s;
        var x = c.getContext('2d'), m = Math.min(img.width, img.height);
        x.drawImage(img, (img.width - m) / 2, (img.height - m) / 2, m, m, 0, 0, s, s);
        val.value = c.toDataURL('image/png'); show();
      };
      img.onerror = function () { window.alert('This picture could not be read.'); };
      img.src = rd.result;
    };
    rd.readAsDataURL(file);
  });
})();
