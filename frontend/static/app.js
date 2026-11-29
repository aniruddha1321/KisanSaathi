/* ═══════════════════════════════════════════════════════════════════════════
   KisanSaathi+ — app.js  v2
   Language-first flow → Voice → Extract → Confirm → Match → Offer → Book → Done
   ═══════════════════════════════════════════════════════════════════════════ */
'use strict';

// ── State ──────────────────────────────────────────────────────────────────────
const STATE = {
  lang: 'hi',
  langBcp: 'hi-IN',
  role: 'farmer',
  userId: 'farmer_01',
  sessionId: (crypto?.randomUUID?.() || Math.random().toString(36).slice(2)),
  extracted: null,
  currentRequest: null,
  currentOffer: null,
  currentBooking: null,
  lastTtsText: '',
  retries: 0,
  typedChars: 0,
  startTime: null,
  negRound: 1,
  selectedOwnerId: null,
  selectedRequestId: null,
  rating: 0,
};

// ── Language metadata ──────────────────────────────────────────────────────────
const LANGS = {
  hi: { bcp:'hi-IN',  name:'हिंदी',    continueText:'जारी रखें →',   speakLabel:'बोलें',  statusDefault:'बोलने के लिए बड़ा बटन दबाएं', confirmHint:'सही है? हाँ बोलें।' },
  mr: { bcp:'mr-IN',  name:'मराठी',    continueText:'पुढे जा →',      speakLabel:'बोला',   statusDefault:'मोठे बटण दाबा आणि बोला',      confirmHint:'बरोबर आहे का? हो सांगा.' },
  bn: { bcp:'bn-IN',  name:'বাংলা',    continueText:'এগিয়ে যান →',   speakLabel:'বলুন',   statusDefault:'বড় বোতাম টিপুন এবং বলুন',     confirmHint:'ঠিক আছে? হ্যাঁ বলুন।' },
  ta: { bcp:'ta-IN',  name:'தமிழ்',    continueText:'தொடர் →',       speakLabel:'பேசுங்',  statusDefault:'பெரிய பொத்தானை அழுத்தி பேசுங்', confirmHint:'சரியா? ஆம் சொல்லுங்கள்.' },
  te: { bcp:'te-IN',  name:'తెలుగు',   continueText:'కొనసాగించు →',  speakLabel:'మాట్లాడు',statusDefault:'పెద్ద బటన్ నొక్కి మాట్లాడండి',   confirmHint:'సరైనదా? అవును చెప్పండి.' },
  kn: { bcp:'kn-IN',  name:'ಕನ್ನಡ',   continueText:'ಮುಂದುವರಿಸಿ →',  speakLabel:'ಮಾತಾಡಿ', statusDefault:'ದೊಡ್ಡ ಬಟನ್ ಒತ್ತಿ ಮಾತಾಡಿ',       confirmHint:'ಸರಿಯಾ? ಹೌದು ಎನ್ನಿ.' },
  ml: { bcp:'ml-IN',  name:'മലയാളം',   continueText:'തുടരുക →',      speakLabel:'സംസാരിക്കൂ',statusDefault:'വലിയ ബട്ടൺ അമർത്തി സംസാരിക്കൂ', confirmHint:'ശരിയോ? ഉം പറയൂ.' },
  gu: { bcp:'gu-IN',  name:'ગુજરાતી',  continueText:'આગળ વધો →',     speakLabel:'બોલો',   statusDefault:'મોટું બટન દબાવો અને બોલો',      confirmHint:'સાચું છે? હા કહો.' },
  pa: { bcp:'pa-IN',  name:'ਪੰਜਾਬੀ',   continueText:'ਅੱਗੇ ਜਾਓ →',    speakLabel:'ਬੋਲੋ',   statusDefault:'ਵੱਡਾ ਬਟਨ ਦਬਾ ਕੇ ਬੋਲੋ',       confirmHint:'ਠੀਕ ਹੈ? ਹਾਂ ਕਹੋ।' },
  or: { bcp:'or-IN',  name:'ଓଡ଼ିଆ',   continueText:'ଆଗକୁ ଯାଆ →',    speakLabel:'କୁହ',    statusDefault:'ବଡ ବଟନ ଦବାଇ କୁହ',           confirmHint:'ଠିକ ଅଛି? ହଁ କୁହ।' },
  as: { bcp:'as-IN',  name:'অসমীয়া',  continueText:'আগবাঢ়ক →',      speakLabel:'কওক',    statusDefault:'ডাঙৰ বুটামটো টিপক আৰু কওক',    confirmHint:'ঠিক আছেনে? হয় কওক।' },
  ur: { bcp:'ur-PK',  name:'اردو',     continueText:'جاری رکھیں ←',  speakLabel:'بولیں',  statusDefault:'بڑا بٹن دبائیں اور بولیں',      confirmHint:'ٹھیک ہے؟ ہاں کہیں۔' },
  en: { bcp:'en-IN',  name:'English',  continueText:'Continue →',    speakLabel:'Speak',  statusDefault:'Press the big button and speak',  confirmHint:'Is that right? Say Yes or No.' },
};

// ── DOM helpers ────────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const micBtn       = $('mic-btn');
const statusText   = $('status-text');
const statusIcon   = $('status-icon');
const replayBtn    = $('replay-btn');
const liveTranscript = $('live-transcript');
const transcriptBox  = $('transcript-box');
const confFill     = $('conf-fill');
const confLabel    = $('conf-label');
const offlineBanner= $('offline-banner');

// ── Screen navigation ──────────────────────────────────────────────────────────
function showScreen(id) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  const target = $(id);
  if (target) target.classList.add('active');
  // Update sidebar active state
  document.querySelectorAll('.nav-item').forEach(b => {
    b.classList.toggle('active', b.dataset.screen === id);
  });
  // close sidebar on mobile
  closeSidebar();
}

// ── Status bar ─────────────────────────────────────────────────────────────────
function setStatus(icon, msg) {
  statusIcon.textContent = icon;
  statusText.textContent  = msg;
}

// ── Language application ───────────────────────────────────────────────────────
function applyLanguage(code) {
  const meta = LANGS[code] || LANGS['hi'];
  STATE.lang    = code;
  STATE.langBcp = meta.bcp;
  // Update UI text
  $('mic-label-text').textContent   = meta.speakLabel;
  $('lang-display').textContent     = `🌐 ${meta.name}`;
  $('confirm-hint-text').textContent= meta.confirmHint;
  setStatus('🌾', meta.statusDefault);
  // Store preference
  try { localStorage.setItem('ks_lang', code); } catch {}
}

// ── TTS ────────────────────────────────────────────────────────────────────────
let currentAudio = null;

async function speak(text, lang = STATE.lang) {
  STATE.lastTtsText = text;
  setStatus('🔊', text);
  updateDev({ tts_text: text });

  // Try Bhashini TTS
  try {
    const res = await api('/api/tts', 'POST', { text, language: lang });
    if (res.audio_base64) {
      const bytes = Uint8Array.from(atob(res.audio_base64), c => c.charCodeAt(0));
      const blob  = new Blob([bytes], { type: 'audio/wav' });
      const url   = URL.createObjectURL(blob);
      if (currentAudio) currentAudio.pause();
      currentAudio = new Audio(url);
      await currentAudio.play().catch(() => {});
      return;
    }
  } catch {}

  // Browser TTS fallback
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang  = STATE.langBcp;
    utt.rate  = 0.9;
    window.speechSynthesis.speak(utt);
  }
}

// ── API ────────────────────────────────────────────────────────────────────────
async function api(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// ── Dev panel (dual: desktop right-panel + mobile bottom drawer) ───────────────
function updateDev(data) {
  const setAll = (suffix) => {
    if (data.lang)       { const e = $(`dv-lang${suffix}`);       if(e) e.textContent = data.lang; }
    if (data.transcript) { const e = $(`dv-transcript${suffix}`); if(e) e.textContent = data.transcript; }
    if (data.confidence !== undefined) { const e = $(`dv-confidence${suffix}`); if(e) e.textContent = (data.confidence*100).toFixed(1)+'%'; }
    if (data.extracted)  { const e = $(`dv-json${suffix}`);       if(e) e.textContent = JSON.stringify(data.extracted, null, 2); }
  };
  setAll('');   // desktop right panel
  setAll('-m'); // mobile drawer

  // Metrics
  ['', '-m'].forEach(s => {
    const mt = $(`m-time${s}`), md = $(`m-typed${s}`), mr = $(`m-retries${s}`);
    if (md) md.textContent = STATE.typedChars;
    if (mr) mr.textContent = STATE.retries;
    if (mt && STATE.startTime && STATE.currentBooking) {
      const secs = Math.round((Date.now() - STATE.startTime)/1000);
      mt.textContent = `${Math.floor(secs/60)}m ${secs%60}s`;
    }
  });
}

// Mobile dev toggle
$('dev-toggle').addEventListener('click', () => $('dev-content-mobile').classList.toggle('hidden'));

// ── Offline ────────────────────────────────────────────────────────────────────
function checkOnline() {
  if (!navigator.onLine) {
    offlineBanner.classList.add('show');
    earcon('error');
  } else {
    offlineBanner.classList.remove('show');
  }
}
window.addEventListener('online',  checkOnline);
window.addEventListener('offline', checkOnline);
checkOnline();

// ── Earcons ────────────────────────────────────────────────────────────────────
let actx;
function earcon(type) {
  try {
    if (!actx) actx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = actx.createOscillator();
    const gain= actx.createGain();
    osc.connect(gain); gain.connect(actx.destination);
    if (type==='success') { osc.frequency.value=880; gain.gain.setValueAtTime(.25,actx.currentTime); osc.frequency.linearRampToValueAtTime(1320,actx.currentTime+.15); }
    if (type==='error')   { osc.frequency.value=200; gain.gain.setValueAtTime(.2,actx.currentTime); }
    if (type==='listen')  { osc.frequency.value=660; gain.gain.setValueAtTime(.12,actx.currentTime); }
    gain.gain.exponentialRampToValueAtTime(0.001, actx.currentTime+.35);
    osc.start(); osc.stop(actx.currentTime+.4);
  } catch {}
}

// ── Web Speech STT ─────────────────────────────────────────────────────────────
let recognition = null;
let isListening  = false;

function startListening(callback = null) {
  if (!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
    setStatus('⚠️', 'Voice not supported. Use Demo buttons below.');
    return;
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  recognition = new SR();
  recognition.lang = STATE.langBcp;
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 3;

  micBtn.classList.add('listening');
  $('mic-label-text').textContent = '...';
  transcriptBox.classList.remove('hidden');
  liveTranscript.textContent = '';
  isListening = true;
  earcon('listen');
  setStatus('👂', 'सुन रहे हैं… / Listening…');

  recognition.onresult = (e) => {
    let interim='', final='';
    for (let i=e.resultIndex; i<e.results.length; i++) {
      if (e.results[i].isFinal) final += e.results[i][0].transcript;
      else interim += e.results[i][0].transcript;
    }
    liveTranscript.textContent = final || interim;
    const conf = e.results[e.resultIndex]?.[0]?.confidence ?? 0.5;
    confFill.style.width  = (conf*100)+'%';
    confFill.style.background = conf < 0.6 ? '#f57c00' : '#2e7d32';
    confLabel.textContent = `Confidence: ${(conf*100).toFixed(0)}%`;
    if (final) {
      if (callback) callback(final, conf);
      else handleTranscript(final, conf);
    }
  };
  recognition.onerror = e => {
    stopListening();
    if (e.error==='no-speech') handleNoisyInput();
    else setStatus('⚠️', 'Error: '+e.error);
  };
  recognition.onend = () => stopListening();
  recognition.start();
}

function stopListening() {
  isListening = false;
  micBtn.classList.remove('listening');
  $('mic-label-text').textContent = LANGS[STATE.lang]?.speakLabel || 'बोलें';
  try { if (recognition) recognition.stop(); } catch {}
}

// ── Noise / retry ──────────────────────────────────────────────────────────────
function handleNoisyInput() {
  STATE.retries++;
  updateDev({});
  if (STATE.retries >= 2) {
    earcon('error');
    speak('Aawaz saaf nahi aayi. Equipment pickers use karein.');
    showIconPicker();
  } else {
    micBtn.classList.add('noise');
    setTimeout(() => micBtn.classList.remove('noise'), 2000);
    speak('Aawaz saaf nahi aayi, dobara bolein.');
  }
}

function showIconPicker() {
  const ex = document.querySelector('.icon-picker-fallback');
  if (ex) ex.remove();
  const wrap = document.createElement('div');
  wrap.className = 'card icon-picker-fallback';
  wrap.style.cssText = 'margin-top:16px;width:100%;max-width:480px';
  wrap.innerHTML = `
    <p class="card-title" style="margin-bottom:12px">📋 क्या चाहिए? / What do you need?</p>
    <div class="chips-row">
      <button class="chip" onclick="quickPick('tractor')">🚜 Tractor</button>
      <button class="chip" onclick="quickPick('rotavator')">⚙️ Rotavator</button>
      <button class="chip" onclick="quickPick('sprayer')">💧 Sprayer</button>
      <button class="chip" onclick="quickPick('thresher')">🌾 Thresher</button>
      <button class="chip chip-amber" onclick="quickPick('labour')">👷 Labour</button>
    </div>`;
  $('screen-home').appendChild(wrap);
}

// ── Quick pick (icon fallback) ─────────────────────────────────────────────────
window.quickPick = function(type) {
  const ex = {
    req_type: type==='labour' ? 'labour' : 'equipment',
    equipment_types: type==='labour' ? [] : [type],
    labour_count: type==='labour' ? 4 : null,
    task: null, crop: null, date: tomorrow(),
    time_slot: 'morning', area_value: 2, area_unit: 'bigha',
    duration: 1, location: null, language: STATE.lang,
  };
  STATE.extracted = ex;
  buildConfirmScreen(ex);
  showScreen('screen-confirm');
};

function tomorrow() {
  const d = new Date(); d.setDate(d.getDate()+1);
  return d.toISOString().split('T')[0];
}

// ── Handle transcript ──────────────────────────────────────────────────────────
async function handleTranscript(text, confidence) {
  updateDev({ transcript: text, confidence, lang: STATE.lang });
  if (confidence < 0.6) { handleNoisyInput(); return; }

  // Check for completion keyword
  const DONE_KW = ['kaam complete','kaam pura','ho gaya','work done','kaam ho gaya','kaam poora'];
  if (DONE_KW.some(k => text.toLowerCase().includes(k)) && STATE.currentBooking) {
    triggerCompletion(); return;
  }

  setStatus('⏳', 'समझ रहे हैं… / Understanding…');
  try {
    const res = await api('/api/extract','POST',{
      transcript: text, language: STATE.lang, session_id: STATE.sessionId
    });
    STATE.extracted = res.extracted;
    updateDev({ extracted: res.extracted });
    if (res.warnings?.length) {
      speak('Kuch galat laga. Dobara bolein: '+res.warnings.join(', '));
      return;
    }
    buildConfirmScreen(res.extracted);
    await speak(res.confirm_text, STATE.lang);
    showScreen('screen-confirm');
  } catch {
    setStatus('❌','Server nahi mila. Network check karein.');
    speak('Server nahi mila.');
  }
}

// ── Confirm screen ─────────────────────────────────────────────────────────────
const EQ_ICONS  = { tractor:'🚜', rotavator:'⚙️', sprayer:'💧', thresher:'🌾', labour:'👷' };
const TASK_ICONS= { harvesting:'🌾', sowing:'🌱', irrigation:'💧', spraying:'🌿', threshing:'⚙️' };
const SLOT_MAP  = { morning:'सुबह / Morning', afternoon:'दोपहर / Afternoon', evening:'शाम / Evening' };

function buildConfirmScreen(ex) {
  const grid = $('confirm-details');
  grid.innerHTML = '';
  const addRow = (icon, label, val) => {
    if (!val && val !== 0) return;
    grid.innerHTML += `
      <span class="detail-icon">${icon}</span>
      <div><div class="detail-val">${val}</div><div class="detail-label">${label}</div></div>`;
  };
  if (ex.req_type==='equipment') {
    const icons = (ex.equipment_types||[]).map(e=>EQ_ICONS[e]||'🔧').join(' ');
    addRow(icons, 'Equipment', (ex.equipment_types||[]).join(' + '));
  } else {
    addRow('👷','Labour / मजदूर', `${ex.labour_count||'?'} लोग / Workers`);
  }
  if (ex.task)       addRow(TASK_ICONS[ex.task]||'🔨','Task / काम', ex.task);
  if (ex.crop)       addRow('🌿','Crop / फसल', ex.crop);
  addRow('📅','Date / तारीख', ex.date);
  if (ex.time_slot)  addRow('⏰','Time / समय', SLOT_MAP[ex.time_slot]||ex.time_slot);
  if (ex.area_value) addRow('📐','Area / क्षेत्र', `${ex.area_value} ${ex.area_unit}`);
}

$('btn-confirm-yes').addEventListener('click', async () => {
  STATE.startTime = Date.now();
  STATE.retries   = 0;
  showScreen('screen-searching');
  earcon('success');
  // animate radius bar
  setTimeout(() => {
    $('radius-fill').style.width = '100%';
    $('radius-label').textContent = '10 km / 10 km';
  }, 100);
  speak('Najdik ke malik dhundh rahe hain…');
  await searchAndMatch();
});

$('btn-confirm-no').addEventListener('click', () => {
  speak('Theek hai, dobara bolein.');
  showScreen('screen-home');
});

// ── Search & match ─────────────────────────────────────────────────────────────
async function searchAndMatch() {
  try {
    const res = await api('/api/request/create','POST',{
      farmer_id: STATE.userId,
      extracted: STATE.extracted,
      lat: 27.18, lon: 82.95,
    });
    STATE.currentRequest = res;
    $('searching-text').textContent = res.message_hi;
    $('match-count-box').classList.remove('hidden');
    $('match-count').textContent = res.matches_found;

    // Update recent list (left panel)
    addToRecentList(STATE.extracted, res.request_id);

    if (res.matches_found === 0) {
      speak('Koi malik nahi mila, 20 km tak dhundh rahe hain.');
      $('radius-label').textContent = '20 km / 20 km';
      setTimeout(async () => {
        const res2 = await api('/api/request/create','POST',{
          farmer_id: STATE.userId,
          extracted: {...STATE.extracted, _radius:20},
          lat:27.18, lon:82.95
        });
        if (res2.matches_found===0) {
          speak('20 km tak bhi koi nahi mila. Baad mein try karein.');
          showScreen('screen-home');
        } else { simulateOwnerOffer(res2); }
      }, 4000);
      return;
    }
    setTimeout(() => {
      speak(res.message_hi);
      setTimeout(() => simulateOwnerOffer(res), 2000);
    }, 1200);
  } catch {
    speak('Server error. Network check karein.');
    showScreen('screen-home');
  }
}

function addToRecentList(ex, reqId) {
  const list = $('recent-list');
  const eq = ex.req_type==='equipment' ? (ex.equipment_types||[]).join('+') : `${ex.labour_count} workers`;
  const item = document.createElement('div');
  item.className = 'mini-card';
  item.innerHTML = `<div class="mc-eq">${EQ_ICONS[ex.equipment_types?.[0]||'labour']||'🌾'} ${eq}</div>
                    <div class="mc-status">📅 ${ex.date} · ⏳ open</div>`;
  list.prepend(item);
}

// ── Simulate owner offer ───────────────────────────────────────────────────────
async function simulateOwnerOffer(matchRes) {
  const match = matchRes.matches?.[0];
  if (!match) { speak('Koi offer nahi aaya.'); return; }
  const area  = STATE.extracted?.area_value || 1;
  const rate  = match.daily_rate || 1200;
  const total = rate * area;
  const fakeOffer = {
    id: 'off_demo_'+Date.now(),
    responder_id: match.owner_id || match.lead_id || 'owner_01',
    name: match.name || 'Ramesh Yadav',
    proposed_time: 'subah 7 baje',
    rate, rate_unit:'bigha', total_amount: total,
    round:1, request_id: matchRes.request_id,
  };
  STATE.currentOffer = fakeOffer;
  STATE.negRound = 1;
  const offerText = `${fakeOffer.name} subah 7 baje aa sakte hain. ₹${rate} per bigha, kul ₹${total}. Manzoor hai?`;
  showNegotiationScreen(fakeOffer);
  speak(offerText, STATE.lang);
}

// ── Negotiation ────────────────────────────────────────────────────────────────
function showNegotiationScreen(offer) {
  $('neg-round').textContent = offer.round;
  $('offer-detail').innerHTML = `
    <p>👤 <strong>${offer.name}</strong></p>
    <p>⏰ ${offer.proposed_time}</p>
    <p>💰 ₹${offer.rate} per ${offer.rate_unit} → कुल / Total: <strong>₹${offer.total_amount}</strong></p>`;
  $('call-owner-box').classList.add('hidden');
  $('neg-actions').classList.remove('hidden');
  showScreen('screen-negotiate');
}

$('btn-accept').addEventListener('click', () => {
  earcon('success');
  STATE.currentBooking = { id:'bkg_'+Date.now(), ...STATE.currentOffer };
  buildBookingConfirmed();
  speak(`Booking pakki! ${STATE.currentOffer?.proposed_time||''} ke liye.`);
  showScreen('screen-confirmed');
  updateDev({});
  loadMetrics();
});

$('btn-reject').addEventListener('click', () => {
  earcon('error');
  speak('Theek hai, doosra malik dhundh rahe hain.');
  showScreen('screen-home');
});

$('btn-change-time').addEventListener('click', () => {
  STATE.negRound++;
  if (STATE.negRound > 3) { showNegLimit(); return; }
  const newTime = prompt('नया समय (जैसे: subah 8 baje):') || 'subah 8 baje';
  speak(`${newTime} bol diya malik ko.`);
  STATE.currentOffer.proposed_time = newTime;
  setTimeout(() => {
    speak(`Malik ne maana: ${newTime}. Manzoor hai?`);
    $('offer-detail').querySelector('p:nth-child(2)').textContent = `⏰ ${newTime}`;
    $('neg-round').textContent = STATE.negRound;
  }, 1500);
});

$('btn-counter-rate').addEventListener('click', () => {
  STATE.negRound++;
  if (STATE.negRound > 3) { showNegLimit(); return; }
  const raw = prompt('नया rate (₹ per bigha):');
  const newRate = parseInt(raw||'0');
  if (!newRate) return;
  if (newRate > 5000) { speak('Rate bahut zyada hai. ₹5000 se kam rakhen.'); return; }
  speak(`₹${newRate} bol diya malik ko.`);
  const area = STATE.extracted?.area_value||1;
  STATE.currentOffer.rate = newRate;
  STATE.currentOffer.total_amount = newRate*area;
  setTimeout(() => {
    speak(`Malik ne maana ₹${newRate}. Manzoor hai?`);
    $('offer-detail').querySelector('p:nth-child(3)').innerHTML =
      `💰 ₹${newRate} per bigha → कुल / Total: <strong>₹${STATE.currentOffer.total_amount}</strong>`;
    $('neg-round').textContent = STATE.negRound;
  }, 1500);
});

function showNegLimit() {
  $('neg-actions').classList.add('hidden');
  $('call-owner-box').classList.remove('hidden');
  speak('Teen rounds ho gaye. Aap dono seedhe baat kar lijiye.');
}

$('btn-call-owner').addEventListener('click', () => {
  alert(`📞 Calling ${STATE.currentOffer?.name||'Malik'}…`);
});

// ── Booking confirmed ──────────────────────────────────────────────────────────
function buildBookingConfirmed() {
  const o = STATE.currentOffer || {};
  $('booking-detail').innerHTML = `
    <p>👤 <strong>${o.name||'Malik'}</strong></p>
    <p>⏰ ${o.proposed_time||'kal subah'}</p>
    <p>💰 ₹${o.total_amount||'—'}</p>
    <p>📅 ${STATE.extracted?.date||''}</p>
    <br>
    <p style="color:var(--green);font-weight:700">📲 Reminder: शाम और 1 घंटे पहले</p>`;
}

$('btn-to-home').addEventListener('click', () => {
  showScreen('screen-home');
  speak('Badhiya! Kuch aur chahiye toh bolein.');
});

// ── Completion ─────────────────────────────────────────────────────────────────
window.triggerCompletion = function() {
  speak('Kaam poora hua! Kitna paisa diya? Aur 1 se 5 mein rating?');
  showScreen('screen-complete');
};

window.setPayment = val => {
  $('payment-input').value = val;
};

window.setOwnerTime = val => {
  $('owner-time-input').value = val;
};

document.querySelectorAll('.star').forEach(btn => {
  btn.addEventListener('click', () => {
    STATE.rating = parseInt(btn.dataset.v);
    document.querySelectorAll('.star').forEach((s,i) => s.classList.toggle('active', i < STATE.rating));
  });
});

$('btn-submit-complete').addEventListener('click', async () => {
  const amount = parseFloat($('payment-input').value)||0;
  if (!amount) { speak('Amount daalen.'); return; }
  if (!STATE.rating) { speak('Rating chunein.'); return; }
  try {
    if (STATE.currentBooking?.id && !STATE.currentBooking.id.startsWith('bkg_demo')) {
      await api('/api/booking/complete','POST',{
        booking_id: STATE.currentBooking.id,
        payment_amount: amount, rating: STATE.rating,
      });
    }
    earcon('success');
    speak(`Shukriya! ${STATE.rating} star. KisanSaathi+ use karne ka dhanyavaad!`);
    setTimeout(() => showScreen('screen-home'), 3000);
  } catch { speak('Save nahi hua. Phir try karein.'); }
});

// ── Mic button ─────────────────────────────────────────────────────────────────
micBtn.addEventListener('click', () => {
  if (isListening) { stopListening(); return; }
  STATE.retries = 0;
  startListening();
});

// Spacebar shortcut
document.addEventListener('keydown', e => {
  if (e.code==='Space' && document.activeElement===document.body) {
    e.preventDefault(); micBtn.click();
  }
});

// ── Replay ─────────────────────────────────────────────────────────────────────
replayBtn.addEventListener('click', () => {
  if (STATE.lastTtsText) speak(STATE.lastTtsText, STATE.lang);
});

// ── Role toggle ────────────────────────────────────────────────────────────────
$('role-toggle').addEventListener('click', () => {
  if (STATE.role==='farmer') {
    STATE.role='owner'; STATE.userId='owner_01';
    $('role-toggle').textContent='🔧 Owner';
    speak('Owner mode. Incoming requests dekhein.');
    loadOwnerRequests();
    showScreen('screen-owner');
  } else {
    STATE.role='farmer'; STATE.userId='farmer_01';
    $('role-toggle').textContent='👨‍🌾 Farmer';
    speak('Farmer mode. Bolen apni jarurat.');
    showScreen('screen-home');
  }
});

// ── Sidebar ────────────────────────────────────────────────────────────────────
function openSidebar() {
  $('sidebar').classList.add('open');
  $('sidebar-overlay').classList.remove('hidden');
}
function closeSidebar() {
  $('sidebar').classList.remove('open');
  $('sidebar-overlay').classList.add('hidden');
}
$('menu-btn').addEventListener('click', openSidebar);
$('close-sidebar').addEventListener('click', closeSidebar);
$('sidebar-overlay').addEventListener('click', closeSidebar);

document.querySelectorAll('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => {
    const target = btn.dataset.screen;
    if (!target) return;
    if (target==='screen-lang') {
      $('main-shell').classList.add('hidden');
      const splashEl = $('screen-lang');
      splashEl.style.display = '';
      splashEl.classList.remove('hidden');
      splashEl.classList.add('active');
      closeSidebar();
    } else if (target==='screen-owner') {
      loadOwnerRequests();
      showScreen(target);
    } else {
      showScreen(target);
    }
  });
});

// Change lang button (top bar)
$('change-lang-btn').addEventListener('click', () => {
  $('main-shell').classList.add('hidden');
  const splashEl = $('screen-lang');
  splashEl.style.display = '';        // remove inline override
  splashEl.classList.remove('hidden');
  splashEl.classList.add('active');
});

// ── Owner panel ────────────────────────────────────────────────────────────────
async function loadOwnerRequests() {
  try {
    const res = await api('/api/requests?status=open');
    const list = $('owner-requests-list');
    list.innerHTML = '';
    if (!res.requests.length) { list.innerHTML = '<p class="muted-sm">कोई open request नहीं।</p>'; return; }
    res.requests.forEach(r => {
      const eqs = JSON.parse(r.equipment_types||'[]');
      const card = document.createElement('div');
      card.className = 'req-card';
      card.innerHTML = `
        <h3>🌾 ${eqs.join(' + ')||r.task||'Labour'}</h3>
        <div class="offer-meta">
          <span class="offer-tag">📅 ${r.date}</span>
          <span class="offer-tag">📐 ${r.area_value||'?'} ${r.area_unit}</span>
          <span class="offer-tag">🕑 ${r.time_slot||'—'}</span>
        </div>`;
      card.addEventListener('click', () => {
        STATE.selectedRequestId = r.id;
        $('owner-offer-form').classList.remove('hidden');
        speak(`${eqs.join(' aur ')||'Kaam'} ke liye offer dena hai.`);
      });
      list.appendChild(card);
    });
  } catch { $('owner-requests-list').innerHTML = '<p class="muted-sm">Load nahi hua.</p>'; }
}

$('btn-owner-voice').addEventListener('click', () => {
  startListening((text, conf) => {
    const rateM = text.match(/(\d{3,5})/g);
    const timeM = text.match(/(\d{1,2})\s*baje/);
    if (rateM) $('owner-rate-input').value = rateM[rateM.length-1];
    if (timeM) $('owner-time-input').value = `subah ${timeM[0]}`;
    speak(`${$('owner-time-input').value}, ₹${$('owner-rate-input').value}. Sahi hai?`);
  });
});

$('btn-submit-offer').addEventListener('click', async () => {
  if (!STATE.selectedRequestId) return;
  const time = $('owner-time-input').value || 'subah 7 baje';
  const rate  = parseFloat($('owner-rate-input').value) || 1200;
  if (rate > 5000) { speak('Rate bahut zyada hai.'); return; }
  try {
    const res = await api('/api/offer/submit','POST',{
      request_id: STATE.selectedRequestId,
      responder_id: STATE.userId,
      proposed_time: time, rate, rate_unit:'bigha',
    });
    earcon('success');
    speak('Offer bhej diya! '+res.offer_text_hi);
    $('owner-offer-form').classList.add('hidden');
  } catch { speak('Offer nahi gaya.'); }
});

// ── Metrics (left panel stats) ────────────────────────────────────────────────
async function loadMetrics() {
  try {
    const m = await api('/api/metrics');
    $('st-req').textContent  = m.total_requests;
    $('st-conf').textContent = m.confirmed;
    $('st-done').textContent = m.completed;
  } catch {}
}

// ── Demo mode ─────────────────────────────────────────────────────────────────
async function loadDemoButtons() {
  try {
    const res = await api('/api/demo/phrases');
    const wrap = $('demo-btns');
    wrap.innerHTML = '';
    res.phrases.forEach(p => {
      const btn = document.createElement('button');
      btn.className = 'demo-phrase-btn';
      btn.textContent = p.label;
      btn.onclick = () => runDemoPhrase(p.id);
      wrap.appendChild(btn);
    });
  } catch { $('demo-strip').style.display='none'; }
}

async function runDemoPhrase(phraseId) {
  setStatus('🎭','Demo chal raha hai…');
  try {
    const res = await api(`/api/demo/run/${phraseId}`,'POST');
    liveTranscript.textContent = res.transcript;
    transcriptBox.classList.remove('hidden');
    confFill.style.width = (res.confidence*100)+'%';
    confLabel.textContent = `Confidence: ${(res.confidence*100).toFixed(0)}% (demo)`;
    STATE.extracted = res.extracted;
    applyLanguage(res.language);
    updateDev({ transcript:res.transcript, confidence:res.confidence, lang:res.language, extracted:res.extracted });
    buildConfirmScreen(res.extracted);
    await speak(res.confirm_text, res.language);
    showScreen('screen-confirm');
  } catch { speak('Demo nahi chala. API connected hai?'); }
}

// ══════════════════════════════════════════════════════════════
// LANGUAGE SELECTION FLOW
// ══════════════════════════════════════════════════════════════
let selectedLangOnSplash = 'hi';

document.querySelectorAll('.lang-card').forEach(card => {
  card.addEventListener('click', () => {
    document.querySelectorAll('.lang-card').forEach(c=>c.classList.remove('selected'));
    card.classList.add('selected');
    selectedLangOnSplash = card.dataset.lang;
    // Update continue button text
    const meta = LANGS[selectedLangOnSplash]||LANGS['hi'];
    $('lang-continue-text').textContent = meta.continueText;
  });
});

$('btn-lang-continue').addEventListener('click', () => {
  // Apply chosen language
  applyLanguage(selectedLangOnSplash);
  STATE.lang    = selectedLangOnSplash;
  STATE.langBcp = LANGS[selectedLangOnSplash]?.bcp || 'hi-IN';

  // ── Bulletproof hide splash, show main app ──
  const splashEl = $('screen-lang');
  splashEl.classList.remove('active');
  splashEl.classList.add('hidden');
  splashEl.style.display = 'none';   // belt-and-suspenders

  const shellEl = $('main-shell');
  shellEl.classList.remove('hidden');
  shellEl.style.display = '';        // let flex take over from CSS

  showScreen('screen-home');

  // Welcome message in chosen language
  const welcomes = {
    hi:'KisanSaathi+ में आपका स्वागत है! बोलने के लिए बड़ा बटन दबाएं।',
    mr:'KisanSaathi+ मध्ये आपले स्वागत आहे! बोलण्यासाठी मोठे बटण दाबा.',
    bn:'KisanSaathi+-এ স্বাগতম! বলতে বড় বোতাম টিপুন।',
    ta:'KisanSaathi+-க்கு வரவேற்கிறோம்! பேச பெரிய பொத்தானை அழுத்துங்கள்.',
    te:'KisanSaathi+కి స్వాగతం! మాట్లాడటానికి పెద్ద బటన్ నొక్కండి.',
    en:'Welcome to KisanSaathi+! Press the big button to speak.',
  };
  setTimeout(() => speak(welcomes[selectedLangOnSplash]||welcomes['hi'], selectedLangOnSplash), 400);
  loadMetrics();
  loadDemoButtons();
});

// ── Init: check for saved language ────────────────────────────────────────────
(function init() {
  try {
    const saved = localStorage.getItem('ks_lang');
    if (saved && LANGS[saved]) {
      selectedLangOnSplash = saved;
      document.querySelectorAll('.lang-card').forEach(c => {
        c.classList.toggle('selected', c.dataset.lang===saved);
      });
      const meta = LANGS[saved]||LANGS['hi'];
      $('lang-continue-text').textContent = meta.continueText;
    }
  } catch {}

  // Always start with language screen visible, main shell hidden
  $('main-shell').classList.add('hidden');
  $('main-shell').style.display = 'none';

  const splashEl = $('screen-lang');
  splashEl.classList.remove('hidden');
  splashEl.style.display = 'flex';    // ensure it's visible
  splashEl.classList.add('active');

  // Once main-shell is properly shown, remove inline style (let CSS handle it)
  $('btn-lang-continue').addEventListener('click', () => {
    $('main-shell').style.display = '';  // let CSS flex kick in
  }, { once: true });
})();
