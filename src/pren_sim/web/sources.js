/* Eingabequellen im Browser: Mikrofon, Webcam, Foto/Video-Datei, Sim-Kamera (3D).
 * Der Browser liefert NUR die Rohdaten (Ton, Bilder); die Erkennung läuft auf dem Server (Vosk, MediaPipe, OpenCV) –
 * auf dem Raspberry Pi also wirklich auf dem Pi. Mikrofon/Webcam gehören dem Gerät, auf dem der Browser läuft.
 */
'use strict';
const Src = (() => {
  const $ = s => document.querySelector(s);
  const post = (url, body, ctype) => fetch(url, { method: 'POST', headers: { 'Content-Type': ctype || 'application/octet-stream' }, body }).then(r => r.json());
  const postJson = (url, obj) => post(url, JSON.stringify(obj), 'application/json');

  /* ------------------------------------------------------------ Status des Servers */
  let status = null;
  async function refreshStatus() {
    try { status = await (await fetch('/api/vision/status')).json(); } catch (e) { status = null; }
    const el = $('#vStat'), t = $('#vTiming'); if (!el) return;
    if (!status) { el.textContent = 'Server nicht erreichbar'; el.className = 'micstat bad'; return; }
    const ok = x => x.available ? '✓' : '✗ ' + x.hint;
    el.innerHTML = `Sprache (Vosk): ${ok(status.voice)}<br>Gesten (MediaPipe): ${ok(status.gesture)}<br>Knochen (OpenCV): ${ok(status.bone)}` +
      (status.sources.length ? '<br>Server-Quellen: ' + status.sources.map(x => `${x.kind} ${x.source} (${x.fps} fps${x.error ? ', ' + x.error : ''})`).join(', ') : '');
    el.className = 'micstat ' + (status.voice.available && status.gesture.available && status.bone.available ? 'ok' : '');
    const m = status.timing_ms;
    t.textContent = `Server-Rechenzeit: Gesten ${m.gesture ?? '–'} ms · Knochen ${m.bone ?? '–'} ms · Sprache ${m.voice ?? '–'} ms`;
  }

  /* ------------------------------------------------------------ Mikrofon -> Server (Vosk) */
  let micCtx = null, micStream = null, micProc = null, micOn = false, micQueue = Promise.resolve(), micBuf = [], micCount = 0;
  function micLevel(v) { const b = $('#micLevel'); if (b) b.style.width = Math.min(100, Math.round(v * 100)) + '%'; }
  async function micStart() {
    if (!window.isSecureContext || !navigator.mediaDevices) { throw new Error('Mikrofon nur über http://localhost oder https erlaubt.'); }
    micStream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
    micCtx = new AudioContext();
    const srcNode = micCtx.createMediaStreamSource(micStream);
    micProc = micCtx.createScriptProcessor(4096, 1, 1);
    const ratio = micCtx.sampleRate / 16000;
    let pos = 0;
    micProc.onaudioprocess = ev => {
      const x = ev.inputBuffer.getChannelData(0); let rms = 0;
      for (let i = 0; i < x.length; i++) rms += x[i] * x[i];
      micLevel(Math.sqrt(rms / x.length) * 6);
      for (; pos < x.length; pos += ratio) {                    // einfache Dezimation auf 16 kHz (Mittelung über ein Fenster)
        const a = Math.floor(pos), b = Math.min(x.length, Math.floor(pos + ratio)); let s = 0, n = 0;
        for (let i = a; i < b; i++) { s += x[i]; n++; }
        const v = Math.max(-1, Math.min(1, n ? s / n : x[a])); micBuf.push(v < 0 ? v * 32768 : v * 32767);
      }
      pos -= x.length;
      if (micBuf.length >= 4800) {                              // ca. 0.3 s
        const pcm = new Int16Array(micBuf); micBuf = [];
        micQueue = micQueue.then(() => post('/api/audio?inject=1', pcm.buffer)).then(r => { micCount++; onVoice(r); }).catch(() => {});
      }
    };
    srcNode.connect(micProc); micProc.connect(micCtx.destination);
    micOn = true;
  }
  function micStop() {
    micOn = false;
    if (micProc) { micProc.disconnect(); micProc.onaudioprocess = null; micProc = null; }
    if (micStream) { micStream.getTracks().forEach(t => t.stop()); micStream = null; }
    if (micCtx) { micCtx.close(); micCtx = null; }
    micLevel(0);
  }
  let voiceCb = null;
  function onVoice(r) { if (voiceCb && r && !r.error) voiceCb(r); }

  /* ------------------------------------------------------------ Bildquellen -> Server */
  const cv = document.createElement('canvas');
  let mode = null;                       // 'webcam' | 'video' | 'photo' | null
  let stream = null, busy = false, lastSend = 0, raf = 0, lastRes = null, overlayCb = null, srcName = 'cam';

  function draw(res) {
    const ov = $('#srcOverlay'); if (!ov) return;
    const box = $('#camMir').getBoundingClientRect();
    ov.width = box.width; ov.height = box.height;
    const g = ov.getContext('2d'); g.clearRect(0, 0, ov.width, ov.height); if (!res) return;
    // Bild liegt "contain" im Rahmen: Offsets bestimmen
    const iw = res.w, ih = res.h, sc = Math.min(ov.width / iw, ov.height / ih), ox = (ov.width - iw * sc) / 2, oy = (ov.height - ih * sc) / 2;
    const px = x => ox + x * iw * sc, py = y => oy + y * ih * sc;
    const gst = res.gesture;
    if (gst && gst.hand) {
      const L = gst.landmarks, C = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
      g.strokeStyle = gst.label ? '#27d17f' : '#e0aa1e'; g.lineWidth = 2;
      for (const [a, b] of C) { g.beginPath(); g.moveTo(px(L[a][0]), py(L[a][1])); g.lineTo(px(L[b][0]), py(L[b][1])); g.stroke(); }
      g.fillStyle = '#fff'; for (const p of L) { g.beginPath(); g.arc(px(p[0]), py(p[1]), 2.5, 0, 7); g.fill(); }
    }
    for (const b of res.bone || []) {
      g.strokeStyle = '#3cc8ff'; g.lineWidth = 2; g.strokeRect(px(b.bbox[0]), py(b.bbox[1]), b.bbox[2] * iw * sc, b.bbox[3] * ih * sc);
    }
  }
  function label(res) {
    const el = $('#srcLabel'); if (!el) return;
    const parts = [];
    const g = res.gesture;
    if (g) parts.push(g.error ? 'Gesten-Fehler' : !g.hand ? 'keine Hand' : g.label ? `${g.label} ${g.conf.toFixed(2)}` : 'Hand ohne Geste');
    if (res.bone) parts.push(res.bone.length ? `Knochen ${res.bone[0].conf.toFixed(2)} · ${res.bone[0].dist.toFixed(2)} m · ${(res.bone[0].bearing * 57.3).toFixed(0)}°` : 'kein Knochen');
    el.textContent = parts.join('  |  ') || '–';
    el.classList.toggle('hit', !!(g && g.label) || !!(res.bone && res.bone.length));
  }

  async function sendFrame(el, w, h, opts) {
    cv.width = 480; cv.height = Math.round(480 * h / w); cv.getContext('2d').drawImage(el, 0, 0, cv.width, cv.height);
    const blob = await new Promise(r => cv.toBlob(r, 'image/jpeg', 0.85));
    const q = new URLSearchParams({ want: 'gesture,bone', inject: opts.inject, src: srcName, video: opts.video ? '1' : '0' });
    return post('/api/vision/frame?' + q, blob, 'image/jpeg');
  }

  function loop() {
    if (!mode || mode === 'photo') return;
    raf = requestAnimationFrame(loop);
    const v = $('#srcVideo'); const now = performance.now();
    if (busy || now - lastSend < 70 || v.readyState < 2 || v.paused && mode === 'video') return;
    busy = true; lastSend = now;
    const inj = $('#chkInject').checked ? 'gesture' : '';
    sendFrame(v, v.videoWidth, v.videoHeight, { inject: inj, video: true })
      .then(res => { if (res.error) { $('#srcLabel').textContent = res.error; return; } lastRes = res; draw(res); label(res); })
      .catch(() => {}).finally(() => { busy = false; });
  }

  function show(on, flip) { $('#camPrev').hidden = !on; $('#camMir').classList.toggle('flip', !!flip); }
  function stopSource() {
    cancelAnimationFrame(raf);
    if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
    const v = $('#srcVideo'); v.pause(); v.srcObject = null; v.removeAttribute('src'); v.hidden = false; $('#srcImg').hidden = true;
    if (mode === 'webcam') postJson('/api/gesture_live', { label: null, conf: 0 }).catch(() => {});
    mode = null; lastRes = null; draw(null); show(false);
  }
  async function webcamStart() {
    stopSource();
    if (!window.isSecureContext || !navigator.mediaDevices) throw new Error('Kamera nur über http://localhost oder https erlaubt.');
    stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, facingMode: 'user' }, audio: false });
    const v = $('#srcVideo'); v.srcObject = stream; v.hidden = false; $('#srcImg').hidden = true; await v.play();
    mode = 'webcam'; srcName = 'cam'; show(true, true); loop();
  }
  async function fileStart(file) {
    stopSource();
    const url = URL.createObjectURL(file);
    if (file.type.startsWith('image/')) {
      const img = $('#srcImg'); $('#srcVideo').hidden = true; img.hidden = false;
      await new Promise((ok, err) => { img.onload = ok; img.onerror = err; img.src = url; });
      mode = 'photo'; srcName = 'file'; show(true, false);
      const res = await sendFrame(img, img.naturalWidth, img.naturalHeight, { inject: '', video: false });
      if (res.error) { $('#srcLabel').textContent = res.error; return; }
      lastRes = res; draw(res); label(res);
    } else {
      const v = $('#srcVideo'); v.hidden = false; $('#srcImg').hidden = true; v.loop = true; v.muted = true; v.src = url; await v.play();
      mode = 'video'; srcName = 'file'; show(true, false); loop();
    }
  }
  async function calibrateAt(ev) {
    if (!mode || !lastRes) return;
    const box = $('#camMir').getBoundingClientRect(), iw = lastRes.w, ih = lastRes.h, sc = Math.min(box.width / iw, box.height / ih);
    const ox = (box.width - iw * sc) / 2, oy = (box.height - ih * sc) / 2;
    let x = (ev.clientX - box.left - ox) / (iw * sc); const y = (ev.clientY - box.top - oy) / (ih * sc);
    if ($('#camMir').classList.contains('flip')) x = 1 - x;                       // gespiegelte Webcam-Anzeige
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    const r = await postJson('/api/vision/calibrate', { src: srcName, x, y });
    $('#srcLabel').textContent = r.error ? r.error : `Farbe kalibriert (H${r.median_hsv[0]} S${r.median_hsv[1]} V${r.median_hsv[2]})`;
    if (mode === 'photo') { const f = $('#fileIn').files[0]; if (f) fileStart(f); }
  }

  /* ------------------------------------------------------------ Sim-Kamera (3D) -> echter Knochen-Detektor */
  let simTimer = null, simBusy = false, simDets = [];
  function simStart(onDets) {
    clearInterval(simTimer);
    simTimer = setInterval(async () => {
      if (simBusy) return; simBusy = true;
      try {
        const blob = await Scene3D.captureCamera(320);
        if (!blob) return;
        const res = await post('/api/vision/frame?want=bone&inject=bone&src=sim&video=0', blob, 'image/jpeg');
        if (!res.error) onDets(res.bone || [], res);
      } catch (e) { /* Server weg */ } finally { simBusy = false; }
    }, 120);
  }
  function simStop() { clearInterval(simTimer); simTimer = null; }

  return {
    refreshStatus, micStart, micStop, get micOn() { return micOn; }, set onVoice(f) { voiceCb = f; },
    webcamStart, fileStart, stopSource, calibrateAt, simStart, simStop, get mode() { return mode; },
    get micSeconds() { return micCount; },
  };
})();
