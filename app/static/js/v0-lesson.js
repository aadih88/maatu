const params = new URLSearchParams(window.location.search);
const lessonId = params.get('id');

document.getElementById('brandMarkHome').innerHTML = icon('headphones', 24);
document.getElementById('brandMarkFooter').innerHTML = icon('headphones', 20);
document.getElementById('iconHeaderCta').innerHTML = icon('arrowRight', 15);
document.getElementById('iconBack').innerHTML = icon('chevronLeft', 15);
document.getElementById('iconFooterArrow').innerHTML = icon('arrowRight', 14);
document.getElementById('tipIcon').innerHTML = icon('sparkle', 16);
document.getElementById('iconRecordingNote').innerHTML = icon('headphones', 16);

function escapeHtml(s) {
  return (s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function noAudioNote() {
  return `<p class="no-audio-note">${icon('mic', 13)} Recording not included in the public repo.</p>`;
}

function speakerName(speaker) {
  if (speaker === 'mother') return "Aditya's mother";
  if (speaker === 'you') return 'you';
  return 'Aditya';
}

function consentLine(speaker) {
  if (speaker === 'you') return '<p class="tag" style="margin:4px 0 0;">Your own test recording &mdash; not a family lesson, no consent record needed.</p>';
  return `<p class="tag" style="margin:4px 0 0;">Recorded by ${escapeHtml(speakerName(speaker))}. Speaker consent on file.
    <button class="consentPlayBtn" data-speaker="${escapeHtml(speaker)}" style="margin-left:6px;padding:2px 8px;font-size:9px;">${icon('headphones', 11)} Hear it</button>
    <span class="consentNote"></span></p>`;
}

function adminRow(lesson) {
  const deleteBtn = lesson.speaker === 'you'
    ? `<button class="deleteOwnBtn" data-id="${escapeHtml(lesson.id)}">${icon('trash', 13)} Delete this test recording</button>`
    : '';
  return `
    <div class="lesson-footer-nav" style="margin-top:8px;">
      <a href="/api/lessons/${encodeURIComponent(lesson.id)}/export.json">${icon('download', 14)} Export lesson data (JSON, text only)</a>
      ${deleteBtn}
    </div>
  `;
}

function wireAdminRow(container, lesson) {
  const btn = container.querySelector('.deleteOwnBtn');
  if (!btn) return;
  btn.addEventListener('click', async () => {
    const stem = btn.dataset.id.replace(/^own_/, '');
    const res = await fetch(`/api/own-recordings/${encodeURIComponent(stem)}`, { method: 'DELETE' });
    if (res.ok) {
      window.location.href = '/library.html';
    } else {
      btn.textContent = 'Could not delete -- try again.';
    }
  });
}

function wireConsentLinks(container) {
  container.querySelectorAll('.consentPlayBtn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const note = btn.nextElementSibling;
      note.textContent = '';
      const url = `/api/speakers/${encodeURIComponent(btn.dataset.speaker)}/consent_audio`;
      const res = await fetch(url);
      if (!res.ok) {
        note.textContent = ' Recording not included in the public repo.';
        return;
      }
      new Audio(url).play();
    });
  });
}

function resultChip(r) {
  const cls = `result-${r.result}`;
  const suffix = r.result === 'missed' ? ' (missed)' : r.result === 'not_recognised' ? ' (not recognised)' : '';
  return `<span class="${cls}">${escapeHtml(r.text)}${suffix}</span>`;
}

let language = 'en';

function meaningText(unit) {
  return language === 'en' ? unit.meaning_en : (unit.meaning_hi || null);
}

// ---- "Try saying it": one-shot record + honest icon feedback, never a score ----

function wireTryItButton(container, lessonIdLocal, unitKey) {
  const btn = container.querySelector('.practice-button');
  const resultArea = container.querySelector('.result-chips');
  let recorder = null;
  let chunks = null;
  let stream = null;
  let recording = false;

  btn.addEventListener('click', async () => {
    if (!recording) {
      resultArea.innerHTML = '<span class="tag">Recording&hellip; click again to stop.</span>';
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorder = new MediaRecorder(stream);
      chunks = [];
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.start();
      recording = true;
      btn.innerHTML = `${icon('stop', 14)} Stop`;
      return;
    }
    recording = false;
    btn.innerHTML = `${icon('mic', 14)} Try saying it`;
    const stopped = new Promise((resolve) => { recorder.onstop = resolve; });
    recorder.stop();
    await stopped;
    stream.getTracks().forEach((t) => t.stop());
    resultArea.innerHTML = '<span class="tag">Scoring&hellip;</span>';
    const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
    const form = new FormData();
    form.append('unit', unitKey);
    form.append('audio', blob, 'attempt.webm');
    const res = await fetch(`/api/lessons/${lessonIdLocal}/attempt`, { method: 'POST', body: form });
    const data = await res.json();
    if (data.asr_available) {
      resultArea.innerHTML = data.results.map(resultChip).join(' ');
    } else {
      const url = URL.createObjectURL(blob);
      resultArea.innerHTML = `<span class="tag">No ASR installed in this profile &mdash; here's your attempt to compare by ear:</span>`;
      const a = document.createElement('audio');
      a.src = url;
      resultArea.appendChild(a);
      enhanceAudio(a, { variant: 'compact' });
    }
  });
}

// ---- "Say it in pieces" + hands-free Listen Mode over this unit's chain pairs ----

function wirePieces(container, lessonIdLocal, unitKey, unit) {
  const playerEl = container.querySelector('.piecesPlayer');
  enhanceAudio(playerEl, { variant: 'compact' });
  const progressEl = container.querySelector('.piecesProgress');
  const startBtn = container.querySelector('.piecesStart');
  const pauseBtn = container.querySelector('.piecesPause');
  const resumeBtn = container.querySelector('.piecesResume');
  const stopBtn = container.querySelector('.piecesStop');

  const base = unitKey === 'main' ? `/api/lessons/${lessonIdLocal}` : `/api/lessons/${lessonIdLocal}/sentence`;
  const ctl = new ListenModeController({
    listenData: unit.listen_mode,
    playerEl,
    chainUrlFn: (pair) => `${base}/chain/${pair.pair_idx}.wav`,
    phraseUrlFn: () => `${base}/audio/phrase`,
    onProgress: (step, i, total) => { progressEl.textContent = `Piece ${i + 1} of ${total}`; },
    onDone: () => { progressEl.textContent = 'Done. Press start to go again.'; setMode('idle'); },
  });

  function setMode(mode) {
    startBtn.style.display = mode === 'idle' ? '' : 'none';
    pauseBtn.style.display = mode === 'running' ? '' : 'none';
    resumeBtn.style.display = mode === 'paused' ? '' : 'none';
    stopBtn.style.display = mode === 'running' || mode === 'paused' ? '' : 'none';
  }
  setMode('idle');
  startBtn.addEventListener('click', () => { setMode('running'); ctl.start(); });
  pauseBtn.addEventListener('click', () => { ctl.pause(); setMode('paused'); });
  resumeBtn.addEventListener('click', () => { ctl.resume(); setMode('running'); });
  stopBtn.addEventListener('click', () => { ctl.stop(); setMode('idle'); progressEl.textContent = 'Stopped.'; });
}

// ---- One unit (main phrase, or the bonus sentence) ----

function renderUnitCard(lesson, unitKey, unit, options) {
  const isBonus = unitKey === 'sentence';
  const audioBase = unitKey === 'main' ? `/api/lessons/${lesson.id}` : `/api/lessons/${lesson.id}/sentence`;
  const phraseAvailable = unit.audio.phrase && unit.audio.phrase.available;
  const meaning = meaningText(unit);
  const hasPairs = unit.chain_pairs && unit.chain_pairs.length > 0;
  const nextLesson = (options && options.nextMultiWordLesson) || null;

  let piecesBody;
  if (hasPairs && phraseAvailable) {
    piecesBody = `
      <div class="pieces-stepper">
        <audio class="piecesPlayer"></audio>
        <button class="practice-button piecesStart">${icon('play', 14)} Start</button>
        <button class="practice-button piecesPause" style="display:none;">${icon('pause', 14)} Pause</button>
        <button class="practice-button piecesResume" style="display:none;">${icon('play', 14)} Resume</button>
        <button class="practice-button piecesStop" style="display:none;">${icon('stop', 14)} Stop</button>
        <span class="pieces-progress piecesProgress">Not started.</span>
      </div>
      <p class="scheme-note" style="margin-top:6px;">One beep: your turn, say it out loud. Two lower beeps: listen for the next piece. Only the real recording plus tones &mdash; no synthesised speech. This is Listen Mode: hands-free, works with eyes closed.</p>
    `;
  } else if (hasPairs) {
    piecesBody = noAudioNote();
  } else {
    piecesBody = `
      <p class="tag">This is one word, so there's nothing to cut into overlapping pieces (that needs two or more words, and we don't have timing inside a single word to split it further).</p>
      ${nextLesson
        ? `<p class="tag" style="margin-top:6px;"><a href="/lesson.html?id=${encodeURIComponent(nextLesson.id)}">${icon('arrowRight', 12)} Try it on "${escapeHtml(nextLesson.title)}" instead &mdash; it has ${nextLesson.wordCount} words</a></p>`
        : ''}
    `;
  }

  const html = `
    <article class="voice-player-card" aria-label="Kannada pronunciation player">
      <div class="voice-player-top">
        <span class="speaker-avatar" aria-hidden="true">${escapeHtml((lesson.speaker_info.name || '?')[0])}</span>
        <span class="speaker-details"><strong>${escapeHtml(lesson.speaker_info.name || lesson.speaker)}</strong><small>Kannada pronunciation &middot; real recording</small></span>
        <span class="player-badge">${icon('headphones', 13)} ${isBonus ? 'BONUS: FULL SENTENCE' : 'LISTEN FIRST'}</span>
      </div>
      <div class="player-word-row">
        <div class="player-word-stack">
          <span class="player-roman">${escapeHtml(unit.roman)}</span>
          <span class="player-kannada" lang="kn">${escapeHtml(unit.kannada)}</span>
        </div>
        ${phraseAvailable ? `<button class="main-play-button" aria-label="Play">${icon('play', 20)}</button>` : ''}
      </div>
      <audio class="unitPhraseAudio" ${phraseAvailable ? `src="${audioBase}/audio/phrase"` : ''}></audio>
      ${phraseAvailable ? '' : noAudioNote()}
      <div class="voice-player-bottom"><span>${icon('headphones', 15)} Tap to listen again</span></div>
    </article>

    <section class="word-explainer" aria-labelledby="meaning-title-${unitKey}">
      <div class="explainer-heading"><span class="section-index">01</span><div><div class="eyebrow">${isBonus ? 'BONUS SENTENCE' : 'THE WORD'}</div><h2 id="meaning-title-${unitKey}">See how it makes sense.</h2></div></div>
      <div class="word-meaning-card">
        <div class="word-meaning-main"><span class="meaning-roman">${escapeHtml(unit.roman)}</span><span class="meaning-kannada" lang="kn">${escapeHtml(unit.kannada)}</span></div>
        <div class="meaning-separator"></div>
        <div class="meaning-definition">
          <span class="meaning-label">${language === 'en' ? 'MEANS' : 'अर्थ'}</span>
          <strong>${meaning ? escapeHtml(meaning) : (language === 'hi' ? 'Hindi meaning available as audio only' : 'Meaning not yet available')}</strong>
        </div>
        <div class="meaning-audio-row" id="meaningAudioRow-${unitKey}"></div>
      </div>
    </section>

    <section class="word-explainer" aria-labelledby="pieces-title-${unitKey}">
      <div class="explainer-heading"><span class="section-index">02</span><div><h2 id="pieces-title-${unitKey}">Say it in pieces</h2></div></div>
      ${piecesBody}
    </section>

    <section class="practice-card" aria-labelledby="practice-title-${unitKey}">
      <div class="practice-icon">${icon('mic', 20)}</div>
      <div class="practice-copy">
        <div class="eyebrow">YOUR TURN, WHEN YOU'RE READY</div>
        <h2 id="practice-title-${unitKey}">Try saying it.</h2>
        <p>We'll show which words matched, missed, or weren't recognised &mdash; never a score, never &ldquo;correct&rdquo;.</p>
        <div class="result-chips"></div>
      </div>
      <button class="practice-button">${icon('mic', 14)} Try saying it</button>
    </section>
  `;
  return html;
}

function wireUnit(container, lesson, unitKey, unit) {
  const meaningRow = container.querySelector(`#meaningAudioRow-${unitKey}`);
  if (meaningRow) {
    const field = language === 'en' ? unit.audio.meaning_en : unit.audio.meaning_hi;
    if (field && field.available) {
      const a = document.createElement('audio');
      a.src = `${unitKey === 'main' ? `/api/lessons/${lesson.id}` : `/api/lessons/${lesson.id}/sentence`}/audio/${language === 'en' ? 'meaning_en' : 'meaning_hi'}`;
      meaningRow.innerHTML = `<span class="tag">Hear the explanation:</span>`;
      meaningRow.appendChild(a);
      enhanceAudio(a, { variant: 'compact' });
    } else if (field) {
      meaningRow.innerHTML = noAudioNote();
    }
  }

  const playBtn = container.querySelector('.main-play-button');
  const phraseAudio = container.querySelector('.unitPhraseAudio');
  if (playBtn && phraseAudio) {
    enhanceAudio(phraseAudio, { variant: 'hero' });
    playBtn.remove(); // enhanceAudio already adds its own play control
  }

  if (container.querySelector('.piecesPlayer')) {
    wirePieces(container, lesson.id, unitKey, unit);
  }
  const practiceCard = container.querySelector('.practice-card');
  if (practiceCard) wireTryItButton(practiceCard, lesson.id, unitKey);
}

// ---- Long-form (mother's) lessons: listen and repeat only, no ASR/chain ----
// Segments (if any) come from content/lessons.json, imported from a text
// note the family supplies and refined by ear with the tap-to-mark tool --
// never invented. No script, no scoring: side-by-side listening only.

function renderLongForm(lesson) {
  const field = lesson.audio.full;
  const segs = lesson.segments || [];
  return `
    <div class="lesson-heading"><div><div class="eyebrow"><span class="eyebrow-dot"></span> LISTEN AND REPEAT</div><h1 id="lesson-title">${escapeHtml(lesson.title)}</h1><p>${escapeHtml(lesson.description)}</p>${consentLine(lesson.speaker)}</div></div>
    <article class="long-form-card">
      ${field && field.available ? `<audio class="longFormAudio" src="/api/lessons/${lesson.id}/long_audio"></audio>` : noAudioNote()}
      ${segs.length > 0 ? `
        <div class="pieces-stepper" style="margin:14px 0;">
          <audio class="segListenPlayer"></audio>
          <button class="practice-button segListenStart">${icon('play', 14)} Listen mode: all segments</button>
          <button class="practice-button segListenStop" style="display:none;">${icon('stop', 14)} Stop</button>
          <span class="pieces-progress segListenProgress">Not started.</span>
        </div>
        <p class="scheme-note">One beep: your turn to repeat. Two lower beeps: listen for the next segment.</p>
      ` : ''}
      <div class="segment-list">
        ${segs.length > 0
          ? segs.map((s, i) => `
            <div class="segment-item" data-idx="${i}">
              <strong>Part ${i + 1}</strong>
              ${s.gist && s.gist !== '?' ? `<span class="tag" style="flex:1 1 auto;">${escapeHtml(s.gist)}</span>` : '<span style="flex:1 1 auto;"></span>'}
              ${s.start_ms !== null && s.start_ms !== undefined
                ? `<button class="practice-button segPlayBtn" data-idx="${i}">${icon('headphones', 13)} Play</button>
                   <button class="practice-button segRecordBtn" data-idx="${i}">${icon('mic', 13)} Record & compare</button>`
                : `<span class="tag">no timing yet</span>`}
            </div>
            <div class="segCompareArea" data-idx="${i}"></div>
          `).join('')
          : '<p class="tag">No phrase segments marked yet for this clip &mdash; listen to the whole recording above and repeat what you can, phrase by phrase, by ear.</p>'}
      </div>
      <p class="scheme-note" style="margin-top:10px;">No transcript, no script lens, no automatic scoring for this lesson &mdash; listen, then compare your own recording side by side if you like.</p>
    </article>
  `;
}

function wireLongForm(container, lesson) {
  const segs = lesson.segments || [];
  if (segs.length === 0) return;

  container.querySelectorAll('.segPlayBtn').forEach((btn) => {
    btn.addEventListener('click', () => {
      new Audio(`/api/lessons/${lesson.id}/segment/${btn.dataset.idx}.wav`).play();
    });
  });

  container.querySelectorAll('.segRecordBtn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const area = container.querySelector(`.segCompareArea[data-idx="${btn.dataset.idx}"]`);
      if (btn.dataset.recording === 'true') return;
      btn.dataset.recording = 'true';
      btn.textContent = 'Recording... click to stop';
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks = [];
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
        const a = document.createElement('audio');
        a.src = URL.createObjectURL(blob);
        area.innerHTML = '<span class="tag">Your attempt (not graded):</span>';
        area.appendChild(a);
        enhanceAudio(a, { variant: 'compact' });
        btn.dataset.recording = 'false';
        btn.innerHTML = `${icon('mic', 13)} Record & compare`;
      };
      recorder.start();
      const stopOnce = () => recorder.stop();
      btn.innerHTML = `${icon('stop', 13)} Stop`;
      btn.addEventListener('click', stopOnce, { once: true });
    });
  });

  const listenBtn = container.querySelector('.segListenStart');
  const stopBtn = container.querySelector('.segListenStop');
  const progress = container.querySelector('.segListenProgress');
  const playerEl = container.querySelector('.segListenPlayer');
  if (!listenBtn) return;
  enhanceAudio(playerEl, { variant: 'compact' });
  let running = false;

  listenBtn.addEventListener('click', async () => {
    running = true;
    listenBtn.style.display = 'none';
    stopBtn.style.display = '';
    for (let i = 0; i < segs.length && running; i += 1) {
      const s = segs[i];
      if (s.start_ms === null || s.start_ms === undefined) continue;
      progress.textContent = `Part ${i + 1} of ${segs.length}${s.gist && s.gist !== '?' ? ' -- ' + s.gist : ''}`;
      await playAudioEl(playerEl, `/api/lessons/${lesson.id}/segment/${i}.wav`);
      if (!running) break;
      playBeep();
      await sleep((s.end_ms - s.start_ms) + 1500);
      if (!running) break;
      playEndTone();
      await sleep(400);
    }
    running = false;
    listenBtn.style.display = '';
    stopBtn.style.display = 'none';
    progress.textContent = 'Done. Press start to go again.';
  });
  stopBtn.addEventListener('click', () => {
    running = false;
    playerEl.pause();
    listenBtn.style.display = '';
    stopBtn.style.display = 'none';
    progress.textContent = 'Stopped.';
  });
}

async function load() {
  const res = await fetch(`/api/lessons/${lessonId}`);
  if (!res.ok) {
    document.getElementById('lessonMain').innerHTML = '<p class="tag">Lesson not found.</p>';
    return;
  }
  const lesson = await res.json();
  document.title = `${lesson.title} | Maatu`;
  document.getElementById('breadcrumbCategory').textContent = lesson.category;

  const main = document.getElementById('lessonMain');

  if (lesson.type === 'long_form') {
    main.innerHTML = renderLongForm(lesson) + adminRow(lesson);
    const audioEl = main.querySelector('.longFormAudio');
    if (audioEl) enhanceAudio(audioEl, { variant: 'hero' });
    wireLongForm(main, lesson);
    wireConsentLinks(main);
    wireAdminRow(main, lesson);
    return;
  }

  let nextMultiWordLesson = null;
  const needsFallbackLink = lesson.units.some((u) => !(u.chain_pairs && u.chain_pairs.length > 0));
  if (needsFallbackLink) {
    const allRes = await fetch('/api/lessons');
    const all = await allRes.json();
    const candidates = all
      .filter((l) => l.type === 'phrase' && l.id !== lesson.id && l.kannada)
      .map((l) => ({ ...l, wordCount: l.kannada.trim().split(/\s+/).length }))
      .filter((l) => l.wordCount >= 2)
      .sort((a, b) => a.order - b.order);
    nextMultiWordLesson = candidates[0] || null;
  }

  function renderPhraseLesson() {
    const mainUnit = lesson.units.find((u) => u.key === 'main');
    const sentenceUnit = lesson.units.find((u) => u.key === 'sentence');
    const opts = { nextMultiWordLesson };
    main.innerHTML = `
      <div class="lesson-heading">
        <div><div class="eyebrow"><span class="eyebrow-dot"></span> ${escapeHtml(lesson.category.toUpperCase())}</div><h1 id="lesson-title">${escapeHtml(lesson.title)}</h1><p>${escapeHtml(lesson.description)}</p>${consentLine(lesson.speaker)}</div>
        <div class="language-switch" role="group" aria-label="Explanation language">
          <button data-lang="en" aria-pressed="${language === 'en'}">English</button>
          <button data-lang="hi" aria-pressed="${language === 'hi'}" lang="hi">हिन्दी</button>
        </div>
      </div>
      <div id="mainUnitArea">${renderUnitCard(lesson, 'main', mainUnit, opts)}</div>
      ${sentenceUnit ? `<div id="sentenceUnitArea">${renderUnitCard(lesson, 'sentence', sentenceUnit, opts)}</div>` : ''}
      <div class="lesson-footer-nav"><a href="/library.html">${icon('chevronLeft', 15)} All lessons</a></div>
      ${adminRow(lesson)}
    `;
    wireUnit(document.getElementById('mainUnitArea'), lesson, 'main', mainUnit);
    if (sentenceUnit) wireUnit(document.getElementById('sentenceUnitArea'), lesson, 'sentence', sentenceUnit);
    wireConsentLinks(main);
    wireAdminRow(main, lesson);

    main.querySelectorAll('.language-switch button').forEach((btn) => {
      btn.addEventListener('click', () => { language = btn.dataset.lang; renderPhraseLesson(); });
    });
  }

  renderPhraseLesson();
}

load();
