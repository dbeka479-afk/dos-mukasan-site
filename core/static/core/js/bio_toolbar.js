django.jQuery(function ($) {
  function insertTag(textarea, openTag, closeTag) {
    var start = textarea.selectionStart;
    var end   = textarea.selectionEnd;
    var text  = textarea.value;
    var sel   = text.substring(start, end);
    var replacement = openTag + sel + closeTag;
    textarea.value = text.substring(0, start) + replacement + text.substring(end);
    textarea.selectionStart = start + openTag.length;
    textarea.selectionEnd   = start + openTag.length + sel.length;
    textarea.focus();
  }

  function buildToolbar(textarea) {
    var $ta = $(textarea);
    if ($ta.data('bio-toolbar-built')) return;
    $ta.data('bio-toolbar-built', true);

    var $bar = $('<div class="bio-toolbar"></div>');

    var buttons = [
      { label: 'Ж',   title: 'Жирный',   open: '[жирный]',       close: '[/жирный]',       cls: 'bio-btn--bold' },
      { label: 'К',   title: 'Курсив',   open: '[курсив]',        close: '[/курсив]',        cls: 'bio-btn--italic' },
      { label: 'H1',  title: 'Заголовок',open: '[заголовок]',     close: '[/заголовок]',     cls: '' },
      { label: 'H2',  title: 'Подзаголовок', open: '[подзаголовок]', close: '[/подзаголовок]', cls: '' },
      { label: '≡',   title: 'По ширине',open: '[по_ширине]',     close: '[/по_ширине]',     cls: '' },
      { label: '⊙',   title: 'По центру',open: '[центр]',         close: '[/центр]',         cls: '' },
      { label: '─',   title: 'Разделитель', open: '[разделитель]', close: '',                cls: '' },
    ];

    buttons.forEach(function (b) {
      var $btn = $('<button type="button" class="bio-btn ' + b.cls + '" title="' + b.title + '">' + b.label + '</button>');
      $btn.on('click', function () {
        insertTag(textarea, b.open, b.close);
      });
      $bar.append($btn);
    });

    var $hint = $('<span class="bio-toolbar-hint">Выделите текст → нажмите кнопку</span>');
    $bar.append($hint);

    $ta.before($bar);
  }

  function init() {
    $('textarea[name="bio_full"], textarea[name="bio_short"]').each(function () {
      buildToolbar(this);
    });
  }

  init();

  if (typeof MutationObserver !== 'undefined') {
    var observer = new MutationObserver(function () {
      $('textarea[name="bio_full"], textarea[name="bio_short"]').each(function () {
        buildToolbar(this);
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }
});
