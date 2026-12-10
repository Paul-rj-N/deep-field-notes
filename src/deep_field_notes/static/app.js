document.addEventListener('DOMContentLoaded', function () {
  document.querySelectorAll('[data-dismiss-flash]').forEach(function (button) {
    button.addEventListener('click', function () {
      var flash = button.closest('.flash');
      if (flash) {
        flash.remove();
      }
    });
  });

  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm(form.dataset.confirm)) {
        event.preventDefault();
      }
    });
  });

  var sendForm = document.querySelector('form[action*="/send"]');
  if (sendForm) {
    sendForm.addEventListener('submit', function (event) {
      var dryRun = sendForm.querySelector('input[name="dry_run"]');
      if (dryRun && !dryRun.checked) {
        var ok = window.confirm(
          'This will contact your SMTP server and deliver the edition to every active subscriber. Continue?'
        );
        if (!ok) {
          event.preventDefault();
        }
      }
    });
  }

  var frame = document.getElementById('email-preview');
  document.querySelectorAll('[data-preview-width]').forEach(function (button) {
    button.addEventListener('click', function () {
      document.querySelectorAll('[data-preview-width]').forEach(function (other) {
        other.classList.remove('is-active');
      });
      button.classList.add('is-active');
      if (frame) {
        frame.style.width = button.dataset.previewWidth;
      }
    });
  });
});
