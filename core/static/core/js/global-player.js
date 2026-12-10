(function () {
  'use strict';

  var tracks = [];
  var currentIdx = -1;
  var isPlaying = false;
  var isShuffle = false;
  var repeatMode = 0;

  var audio, bar, playBtn, prevBtn, nextBtn, closeBtn, shuffleBtn, repeatBtn;
  var coverEl, titleEl, albumEl, fillEl, timeEl, volSlider;
  var fullPanel, fullCoverImg, fullTitleEl, fullAlbumEl;
  var fullFill, fullThumb, fullCurrent, fullTotal, fullProgress;
  var fullPlayBtn, fullPrevBtn, fullNextBtn, fullCloseBtn;
  var fullShuffleBtn, fullRepeatBtn, fullVolSlider;
  var fullPlayIcon, miniPlayIcon;
  var lyricsBtn, lyricsBarBtn, lyricsCoverEl, lyricsTitleEl, lyricsAlbumEl, lyricsTextEl;
  var isLyricsOpen = false;
  var emptyLyricsText = '';
  var lyricLines = [];
  var lyricsSynced = false;
  var curLine = -2;
  var lyricsRaf = 0;
  var userScrollUntil = 0;
  var scrollAnim = 0;
  var LEAD = 0.15;
  var volBtn, volWrap, volPopover;

  var ICON_PLAY  = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.14v14l11-7-11-7z"/></svg>';
  var ICON_PAUSE = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 4h4v16H6zm8 0h4v16h-4z"/></svg>';

  function fmt(sec) {
    if (!sec || isNaN(sec)) return '0:00';
    return Math.floor(sec / 60) + ':' + String(Math.floor(sec % 60)).padStart(2, '0');
  }

  function collectTracks() {
    var rows = document.querySelectorAll('.track-row');
    if (rows.length) {
      tracks = Array.from(rows).map(function (row, i) {
        return {
          src:    row.dataset.src,
          title:  row.dataset.title || (row.querySelector('.track-title') || {}).textContent || '—',
          album:  row.dataset.album || 'Дос-Мукасан',
          cover:  row.dataset.cover || '',
          lyrics: row.dataset.lyrics || '',
          timed:  row.dataset.lyricsTimed || '',
          index:  i
        };
      }).filter(function (t) { return t.src; });
    }
  }

  function updateActiveRows() {
    document.querySelectorAll('.track-row').forEach(function (row) {
      row.classList.toggle('playing', Number(row.dataset.index) === currentIdx);
    });
  }

  function setPlayIcon(playing) {
    if (miniPlayIcon) miniPlayIcon.innerHTML = playing ? ICON_PAUSE : ICON_PLAY;
    if (fullPlayIcon)  fullPlayIcon.innerHTML  = playing ? ICON_PAUSE : ICON_PLAY;
  }

  function setCover(el, coverSrc) {
    if (!el) return;
    el.textContent = coverSrc ? '' : '♪';
    if (!coverSrc) return;
    var img = document.createElement('img');
    img.src = coverSrc;
    img.alt = '';
    img.style.cssText = 'width:100%;height:100%;object-fit:cover;display:block';
    el.appendChild(img);
  }

  function updateTrackUI() {
    var track = tracks[currentIdx];
    if (!track) return;
    if (titleEl)      titleEl.textContent      = track.title;
    if (albumEl)      albumEl.textContent      = track.album;
    if (fullTitleEl)  fullTitleEl.textContent  = track.title;
    if (fullAlbumEl)  fullAlbumEl.textContent  = track.album;
    setCover(coverEl, track.cover);
    setCover(fullCoverImg, track.cover);
    if (fullPanel) {
      var bg = document.getElementById('gpFullBg');
      if (bg) bg.style.backgroundImage = track.cover ? 'url("' + track.cover + '")' : '';
    }
    if (lyricsTitleEl) lyricsTitleEl.textContent = track.title;
    if (lyricsAlbumEl) lyricsAlbumEl.textContent = track.album;
    setCover(lyricsCoverEl, track.cover);
    renderLyrics(track);
    updateActiveRows();
  }

  function splitLines(text) {
    return String(text || '').split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
  }

  function parseTimed(raw) {
    if (!raw) return [];
    var data;
    try { data = JSON.parse(raw); } catch (err) { return []; }
    if (!Array.isArray(data)) return [];
    var out = data.filter(function (e) {
      return Array.isArray(e) && typeof e[0] === 'number' && isFinite(e[0]) && e[0] >= 0 && typeof e[1] === 'string';
    }).map(function (e) { return { start: e[0], text: e[1].trim() }; });
    out.sort(function (a, b) { return a.start - b.start; });
    return out.some(function (e) { return e.text; }) ? out : [];
  }

  function makeLine(text, extraClass) {
    var el = document.createElement('div');
    el.className = 'gp-lyric' + (extraClass ? ' ' + extraClass : '');
    var span = document.createElement('span');
    span.className = 'gp-lyric__text';
    span.textContent = text;
    el.appendChild(span);
    lyricsTextEl.appendChild(el);
    return el;
  }

  function renderLyrics(track) {
    if (!lyricsTextEl) return;
    lyricsTextEl.textContent = '';
    lyricLines = [];
    curLine = -2;
    userScrollUntil = 0;
    var timed = parseTimed(track && track.timed);
    var rows = splitLines(track && track.lyrics);
    var hasText = timed.length > 0 || rows.some(function (r) { return r.trim(); });
    lyricsSynced = timed.length > 0;
    lyricsTextEl.classList.toggle('is-synced', lyricsSynced);
    lyricsTextEl.classList.toggle('is-empty', !hasText);
    if (!hasText) {
      lyricsTextEl.textContent = emptyLyricsText || 'Текст песни ещё не добавлен.';
      return;
    }
    if (lyricsSynced) {
      timed.forEach(function (e) {
        var entry = { start: e.start, fill: 1, pause: !e.text };
        entry.el = makeLine(e.text || '♪ ♪ ♪', entry.pause ? 'gp-lyric--pause' : '');
        entry.el.addEventListener('click', function () { seekToLine(entry); });
        lyricLines.push(entry);
      });
      lyricLines.forEach(function (l, i) {
        var next = i + 1 < lyricLines.length ? lyricLines[i + 1].start : l.start + 8;
        var sung = Math.max(2.5, l.el.textContent.length * 0.35);
        l.fill = Math.max(0.3, Math.min(next - l.start, sung));
      });
    } else {
      rows.forEach(function (row) {
        var line = row.trim();
        if (!line) {
          var gap = document.createElement('div');
          gap.className = 'gp-lyric-gap';
          lyricsTextEl.appendChild(gap);
          return;
        }
        makeLine(line);
      });
    }
    lyricsTextEl.scrollTop = 0;
  }

  function seekToLine(entry) {
    if (!audio || !audio.src) return;
    audio.currentTime = entry.start;
    userScrollUntil = 0;
    if (audio.paused) togglePlay();
    syncLyrics(true);
    startLyricsLoop();
  }

  function stopScrollAnim() {
    if (scrollAnim) { cancelAnimationFrame(scrollAnim); scrollAnim = 0; }
  }

  function scrollToLine(idx, instant) {
    if (!lyricsTextEl || Date.now() < userScrollUntil) return;
    var top = 0;
    if (idx >= 0 && lyricLines[idx]) {
      var el = lyricLines[idx].el;
      top = el.offsetTop - lyricsTextEl.clientHeight / 2 + el.offsetHeight / 2;
    }
    top = Math.max(0, Math.min(top, lyricsTextEl.scrollHeight - lyricsTextEl.clientHeight));
    stopScrollAnim();
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var from = lyricsTextEl.scrollTop, dist = top - from;
    if (instant || reduce || Math.abs(dist) < 1) { lyricsTextEl.scrollTop = top; return; }
    var t0 = performance.now(), dur = 550;
    var step = function (now) {
      var k = Math.min(1, (now - t0) / dur);
      k = 1 - Math.pow(1 - k, 3);
      lyricsTextEl.scrollTop = from + dist * k;
      scrollAnim = k < 1 ? requestAnimationFrame(step) : 0;
    };
    scrollAnim = requestAnimationFrame(step);
  }

  function syncLyrics(force) {
    if (!lyricsSynced || !audio || !lyricLines.length) return;
    var t = audio.currentTime + LEAD;
    var idx = -1;
    for (var i = 0; i < lyricLines.length; i++) {
      if (lyricLines[i].start <= t) idx = i; else break;
    }
    if (idx !== curLine || force) {
      var jump = force || audio.seeking || Math.abs(idx - curLine) > 1;
      lyricLines.forEach(function (l, i) {
        l.el.classList.toggle('is-past', i < idx);
        l.el.classList.toggle('is-current', i === idx);
      });
      curLine = idx;
      scrollToLine(idx, jump);
    }
    if (idx >= 0) {
      var l = lyricLines[idx];
      var p = Math.max(0, Math.min(1, (t - l.start) / l.fill));
      l.el.style.setProperty('--fill', (-6 + p * 112).toFixed(1) + '%');
    }
  }

  function lyricsVisible() {
    return isLyricsOpen && fullPanel && fullPanel.classList.contains('open');
  }

  function lyricsLoop() {
    lyricsRaf = 0;
    if (!lyricsSynced || !lyricsVisible() || !audio) return;
    syncLyrics(false);
    if (!audio.paused) lyricsRaf = requestAnimationFrame(lyricsLoop);
  }

  function startLyricsLoop() {
    if (!lyricsRaf && lyricsSynced && lyricsVisible()) lyricsRaf = requestAnimationFrame(lyricsLoop);
  }

  function updateProgress() {
    if (!audio || !audio.duration) return;
    var pct = (audio.currentTime / audio.duration) * 100;
    if (fillEl) fillEl.style.width = pct + '%';
    if (fullFill) fullFill.style.width = pct + '%';
    if (fullThumb) fullThumb.style.left = pct + '%';
    if (timeEl) timeEl.textContent = fmt(audio.currentTime) + ' / ' + fmt(audio.duration);
    if (fullCurrent) fullCurrent.textContent = fmt(audio.currentTime);
    if (fullTotal)   fullTotal.textContent   = fmt(audio.duration);
  }

  function showBar() {
    if (!bar) return;
    bar.style.display = 'flex';
    document.body.classList.add('gp-open');
  }

  function hideBar() {
    if (!bar) return;
    bar.style.display = 'none';
    document.body.classList.remove('gp-open');
    if (fullPanel) fullPanel.classList.remove('open');
    setLyricsMode(false);
    closeVol();
  }

  function loadAndPlay(idx) {
    var track = tracks[idx];
    if (!track || !audio) return;
    currentIdx = idx;
    audio.src = track.src;
    showBar();
    updateTrackUI();
    audio.play().then(function () {
      isPlaying = true;
      setPlayIcon(true);
    }).catch(function () {
      isPlaying = false;
      setPlayIcon(false);
    });
  }

  function togglePlay() {
    if (!audio) return;
    if (!audio.src || currentIdx < 0) {
      if (tracks.length) loadAndPlay(0);
      return;
    }
    if (isPlaying) {
      audio.pause();
      isPlaying = false;
      setPlayIcon(false);
    } else {
      audio.play().then(function () {
        isPlaying = true;
        setPlayIcon(true);
      }).catch(function () {});
    }
  }

  function prevTrack() {
    if (!tracks.length) return;
    loadAndPlay((currentIdx - 1 + tracks.length) % tracks.length);
  }

  function nextTrack() {
    if (!tracks.length) return;
    var idx = (currentIdx + 1) % tracks.length;
    if (repeatMode === 2) idx = currentIdx;
    if (isShuffle && tracks.length > 1) {
      do { idx = Math.floor(Math.random() * tracks.length); } while (idx === currentIdx);
    }
    loadAndPlay(idx);
  }

  function closePlayer() {
    if (audio) { audio.pause(); audio.src = ''; }
    isPlaying = false;
    currentIdx = -1;
    setPlayIcon(false);
    hideBar();
    updateActiveRows();
  }

  function seekBar(e) {
    if (!audio || !audio.duration) return;
    var rect = (e.currentTarget || e.target).getBoundingClientRect();
    var pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    audio.currentTime = pct * audio.duration;
    updateProgress();
  }

  function openFull() {
    if (currentIdx < 0 || !fullPanel) return;
    fullPanel.classList.add('open');
    if (isLyricsOpen) { syncLyrics(true); startLyricsLoop(); }
  }

  function closeFull() {
    if (fullPanel) fullPanel.classList.remove('open');
  }

  function setLyricsMode(on) {
    isLyricsOpen = on;
    if (fullPanel) fullPanel.classList.toggle('lyrics-mode', on);
    if (lyricsBtn) lyricsBtn.classList.toggle('active', on);
    if (lyricsBarBtn) lyricsBarBtn.classList.toggle('active', on);
    if (on) {
      userScrollUntil = 0;
      syncLyrics(true);
      startLyricsLoop();
    }
  }

  function toggleLyrics() {
    if (currentIdx < 0) return;
    if (!fullPanel || !fullPanel.classList.contains('open')) {
      openFull();
      setLyricsMode(true);
      return;
    }
    setLyricsMode(!isLyricsOpen);
  }

  function toggleVol() {
    if (volPopover) volPopover.classList.toggle('open');
  }

  function closeVol() {
    if (volPopover) volPopover.classList.remove('open');
  }

  window.playTrack = function (row) {
    collectTracks();
    var idx = row ? Number(row.dataset.index) : 0;
    loadAndPlay(idx);
  };
  window.gp_togglePlay = function () { togglePlay(); };
  window.gp_prev       = function () { prevTrack(); };
  window.gp_next       = function () { nextTrack(); };
  window.gp_close      = function () { closePlayer(); };
  window.gp_openFull   = function () { openFull(); };
  window.gp_closeFull  = function () { closeFull(); setLyricsMode(false); };
  window.gp_toggleLyrics = function () { toggleLyrics(); };
  window.gp_toggleVol    = function () { toggleVol(); };

  window.gp_collectTracks = function () {
    collectTracks();
    if (currentIdx >= 0) updateActiveRows();
  };
  window.gp_shuffle    = function () {
    isShuffle = !isShuffle;
    if (shuffleBtn)    shuffleBtn.classList.toggle('active', isShuffle);
    if (fullShuffleBtn) fullShuffleBtn.classList.toggle('active', isShuffle);
  };
  window.gp_repeat = function () {
    repeatMode = (repeatMode + 1) % 3;
    var on = repeatMode > 0;
    if (repeatBtn)    repeatBtn.classList.toggle('active', on);
    if (fullRepeatBtn) fullRepeatBtn.classList.toggle('active', on);
  };

  function init() {
    audio        = document.getElementById('gpAudio');
    bar          = document.getElementById('gpBar');
    playBtn      = document.getElementById('gpPlayBtn');
    prevBtn      = document.getElementById('gpPrevBtn');
    nextBtn      = document.getElementById('gpNextBtn');
    closeBtn     = document.getElementById('gpCloseBtn');
    shuffleBtn   = document.getElementById('gpShuffleBtn');
    repeatBtn    = document.getElementById('gpRepeatBtn');
    coverEl      = document.getElementById('gpCover');
    titleEl      = document.getElementById('gpTitle');
    albumEl      = document.getElementById('gpAlbum');
    fillEl       = document.getElementById('gpFill');
    timeEl       = document.getElementById('gpTime');
    volSlider    = document.getElementById('gpVol');
    miniPlayIcon = document.getElementById('gpPlayIcon');

    fullPanel      = document.getElementById('gpFull');
    fullCoverImg   = document.getElementById('gpFullCoverImg');
    fullTitleEl    = document.getElementById('gpFullTitle');
    fullAlbumEl    = document.getElementById('gpFullAlbum');
    fullFill       = document.getElementById('gpFullFill');
    fullThumb      = document.getElementById('gpFullThumb');
    fullCurrent    = document.getElementById('gpFullCurrent');
    fullTotal      = document.getElementById('gpFullTotal');
    fullProgress   = document.getElementById('gpFullProgress');
    fullPlayBtn    = document.getElementById('gpFullPlayBtn');
    fullPrevBtn    = document.getElementById('gpFullPrevBtn');
    fullNextBtn    = document.getElementById('gpFullNextBtn');
    fullCloseBtn   = document.getElementById('gpFullClose');
    fullShuffleBtn = document.getElementById('gpFullShuffleBtn');
    fullRepeatBtn  = document.getElementById('gpFullRepeatBtn');
    fullVolSlider  = document.getElementById('gpFullVol');
    fullPlayIcon   = document.getElementById('gpFullPlayIcon');

    lyricsBtn     = document.getElementById('gpLyricsBtn');
    lyricsBarBtn  = document.getElementById('gpLyricsBarBtn');
    lyricsCoverEl = document.getElementById('gpLyricsCover');
    lyricsTitleEl = document.getElementById('gpLyricsTitle');
    lyricsAlbumEl = document.getElementById('gpLyricsAlbum');
    lyricsTextEl  = document.getElementById('gpLyricsText');
    if (lyricsTextEl) {
      emptyLyricsText = lyricsTextEl.textContent.trim();
      var holdScroll = function () { userScrollUntil = Date.now() + 3500; stopScrollAnim(); };
      lyricsTextEl.addEventListener('wheel', holdScroll, { passive: true });
      lyricsTextEl.addEventListener('touchmove', holdScroll, { passive: true });
    }

    volBtn     = document.getElementById('gpVolBtn');
    volWrap    = document.getElementById('gpVolWrap');
    volPopover = document.getElementById('gpVolPopover');

    if (!audio || !bar) return;

    document.addEventListener('click', function (e) {
      if (volWrap && !volWrap.contains(e.target)) closeVol();
    });

    var progBar = document.getElementById('gpProgress');
    if (progBar) progBar.addEventListener('click', seekBar);
    if (fullProgress) fullProgress.addEventListener('click', seekBar);

    if (volSlider) volSlider.addEventListener('input', function () {
      if (audio) audio.volume = this.value / 100;
      if (fullVolSlider) fullVolSlider.value = this.value;
    });
    if (fullVolSlider) fullVolSlider.addEventListener('input', function () {
      if (audio) audio.volume = this.value / 100;
      if (volSlider) volSlider.value = this.value;
    });

    audio.addEventListener('timeupdate', updateProgress);
    audio.addEventListener('play', startLyricsLoop);
    audio.addEventListener('seeked', function () { syncLyrics(true); startLyricsLoop(); });
    audio.addEventListener('ended', nextTrack);
    audio.addEventListener('loadedmetadata', function () {
      if (timeEl) timeEl.textContent = fmt(audio.currentTime) + ' / ' + fmt(audio.duration);
      if (fullTotal) fullTotal.textContent = fmt(audio.duration);
    });

    document.addEventListener('keydown', function (e) {
      if (['INPUT', 'TEXTAREA'].includes((e.target || {}).tagName)) return;
      if (e.code === 'Space' && currentIdx >= 0) { e.preventDefault(); togglePlay(); }
      if (e.code === 'ArrowLeft'  && audio.src) audio.currentTime = Math.max(0, audio.currentTime - 5);
      if (e.code === 'ArrowRight' && audio.src) audio.currentTime = Math.min(audio.duration || 0, audio.currentTime + 5);
    });

    collectTracks();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
