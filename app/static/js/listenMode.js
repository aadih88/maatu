// Listen Mode: hands-free sequencer. Per phrase: for each overlapping
// word-pair, play it, beep (start-of-turn), leave a silent gap to repeat,
// then sound a second, lower double-beep (end-of-turn) before moving on;
// after all pairs in the phrase, replay the full phrase once; then move to
// the next phrase. Only the elder's own audio plus two short tones -- no
// synthesised speech anywhere (CLAUDE.md rule 5). The two tones are
// deliberately different (pitch and count) so they're easy to tell apart
// with eyes closed -- user testing found a single ambiguous beep left
// people unsure when their turn started and ended.
//
// Pause takes effect at the next clean step boundary (after the current
// clip/gap finishes), not mid-clip. Clips and gaps are short (a few
// seconds), so this stays responsive without the complexity of mid-audio
// cancellation.

function playTones(freq, count, toneMs) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const gapMs = 70;
    for (let i = 0; i < count; i += 1) {
      const startAt = ctx.currentTime + (i * (toneMs + gapMs)) / 1000;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = freq;
      osc.connect(gain);
      gain.connect(ctx.destination);
      gain.gain.setValueAtTime(0.15, startAt);
      gain.gain.exponentialRampToValueAtTime(0.0001, startAt + toneMs / 1000);
      osc.start(startAt);
      osc.stop(startAt + toneMs / 1000);
    }
    setTimeout(() => ctx.close(), count * (toneMs + gapMs) + 50);
  } catch (e) {
    // Web Audio unavailable -- Listen Mode still works, just silently
    // skips the turn-taking tone.
  }
}

// Start-of-turn: one higher beep -- "your turn, say it now".
function playBeep() {
  playTones(880, 1, 250);
}

// End-of-turn: two lower beeps -- "turn's over, listen for the next one".
// Deliberately a different pitch and count from the start beep so the two
// are easy to tell apart with eyes closed.
function playEndTone() {
  playTones(440, 2, 140);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function playAudioEl(el, src) {
  return new Promise((resolve) => {
    el.src = src;
    const onEnded = () => { el.removeEventListener('ended', onEnded); resolve(); };
    el.addEventListener('ended', onEnded);
    el.play();
  });
}

class ListenModeController {
  constructor({ listenData, playerEl, chainUrlFn, phraseUrlFn, uploadAttemptFn, onProgress, onRecordedAttempt, onDone }) {
    this.listenData = listenData;
    this.playerEl = playerEl;
    this.chainUrlFn = chainUrlFn;
    this.phraseUrlFn = phraseUrlFn;
    this.uploadAttemptFn = uploadAttemptFn || (() => {});
    this.onProgress = onProgress || (() => {});
    this.onRecordedAttempt = onRecordedAttempt || (() => {});
    this.onDone = onDone || (() => {});

    this.steps = this._buildSteps();
    this.stepIndex = 0;
    this.running = false;
    this.paused = false;
    this.slower = false;
    this.longerGap = false;
    this.recordingEnabled = false;
    this.micStream = null;
  }

  _buildSteps() {
    const steps = [];
    this.listenData.forEach((phrase, pIdx) => {
      phrase.pairs.forEach((pair, i) => {
        steps.push({ type: 'pair', phraseIdx: pIdx, pair, label: `Phrase ${pIdx + 1}, pair ${i + 1} of ${phrase.pairs.length}` });
      });
      steps.push({ type: 'phrase', phraseIdx: pIdx, phrase, label: `Phrase ${pIdx + 1} (full replay)` });
    });
    return steps;
  }

  async setRecordingEnabled(enabled) {
    this.recordingEnabled = enabled;
    if (enabled && !this.micStream) {
      this.micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }
  }

  setSlower(on) { this.slower = on; }
  setLongerGap(on) { this.longerGap = on; }

  async start() {
    this.running = true;
    this.paused = false;
    this.stepIndex = 0;
    await this._run();
  }

  pause() {
    this.paused = true;
  }

  resume() {
    if (!this.running) return;
    this.paused = false;
    this._run();
  }

  stop() {
    this.running = false;
    this.paused = false;
    this.playerEl.pause();
    if (this.micStream) {
      this.micStream.getTracks().forEach((t) => t.stop());
      this.micStream = null;
    }
  }

  async _recordDuring(gapMs, tagRef) {
    if (!this.recordingEnabled || !this.micStream) {
      await sleep(gapMs);
      return;
    }
    const recorder = new MediaRecorder(this.micStream);
    const chunks = [];
    recorder.ondataavailable = (e) => chunks.push(e.data);
    const stopped = new Promise((resolve) => { recorder.onstop = resolve; });
    recorder.start();
    await sleep(gapMs);
    if (recorder.state !== 'inactive') recorder.stop();
    await stopped;
    const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
    this.onRecordedAttempt({ blob, tagRef });
    this.uploadAttemptFn(blob, tagRef);
  }

  async _run() {
    while (this.running && !this.paused && this.stepIndex < this.steps.length) {
      const step = this.steps[this.stepIndex];
      this.onProgress(step, this.stepIndex, this.steps.length);
      this.playerEl.playbackRate = this.slower ? 0.75 : 1.0;

      if (step.type === 'pair') {
        await playAudioEl(this.playerEl, this.chainUrlFn(step.pair));
        if (this.paused || !this.running) break;
        playBeep();
        const gapMs = (step.pair.end_ms - step.pair.start_ms + 1000) * (this.longerGap ? 1.6 : 1);
        await this._recordDuring(gapMs, step.pair.pair_idx);
        if (this.running) playEndTone();
      } else {
        await playAudioEl(this.playerEl, this.phraseUrlFn(step.phrase));
        await sleep(400);
      }

      if (this.paused || !this.running) break;
      this.stepIndex += 1;
    }

    if (this.running && this.stepIndex >= this.steps.length) {
      this.running = false;
      this.stop();
      this.onDone();
    }
  }
}
