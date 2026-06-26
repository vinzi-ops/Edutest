/**
 * app.js — EduTest SPA Controller
 *
 * Manages all view transitions, API communication, timer,
 * drag-and-drop, score ring animation, and question palette.
 *
 * Architecture: single AppState object + pure render functions.
 * No framework — vanilla JS only.
 */

'use strict';

/* ════════════════════════════════════════════════════
   1. APPLICATION STATE
════════════════════════════════════════════════════ */
const AppState = {
  step:          1,          // 1–6
  standard:      null,       // '10' | '11' | '12'
  subject:       null,       // e.g. 'physics'
  subjectLabel:  null,       // e.g. 'Physics'
  mode:          'mcq',      // 'mcq' | 'descriptive'
  numQuestions:  10,

  // Phase 3 — student contact (required for descriptive mode only,
  // so a verified result has somewhere to be delivered)
  studentName:   '',
  studentEmail:  '',

  // Exam session (populated after /api/generate/)
  sessionId:     null,
  questions:     [],
  timerMinutes:  30,

  // MCQ runtime
  currentQIndex: 0,
  answers:       {},          // { questionId: selectedOptionIndex }
  skipped:       new Set(),

  // Descriptive runtime
  uploadedFile:  null,
  descStage:     1,           // 1 = writing stage, 2 = upload stage

  // Result
  scoreData:     null,
  submissionData: null,
};


/* ════════════════════════════════════════════════════
   2. DOM REFERENCES
════════════════════════════════════════════════════ */
const $ = id => document.getElementById(id);
const $$ = sel => document.querySelectorAll(sel);

const Views = {
  welcome:     $('view-welcome'),
  standard:    $('view-standard'),
  subject:     $('view-subject'),
  mode:        $('view-mode'),
  mcq:         $('view-mcq'),
  descriptive: $('view-descriptive'),
  resultMcq:   $('view-result-mcq'),
  resultDesc:  $('view-result-desc'),
};

const ProgressFill  = $('progressFill');
const ProgressSteps = $$('.ps');

// Timer
let timerInterval = null;
let timerSeconds  = 0;


/* ════════════════════════════════════════════════════
   3. VIEW MANAGER
════════════════════════════════════════════════════ */

/**
 * Show a named view and hide all others.
 * Updates the progress rail.
 * @param {string} viewName - key in Views object
 * @param {number} step     - 1–6
 */
function showView(viewName, step) {
  AppState.step = step;

  Object.values(Views).forEach(v => {
    v.hidden = true;
    v.style.animation = '';
  });

  const target = Views[viewName];
  target.hidden = false;
  // Re-trigger animation
  void target.offsetWidth;
  target.style.animation = 'slideIn 0.4s cubic-bezier(.4,0,.2,1) both';

  updateProgressRail(step);
}

function updateProgressRail(step) {
  // Fill width: step 1 = 0%, step 6 = 100%
  const pct = ((step - 1) / 5) * 100;
  ProgressFill.style.width = pct + '%';

  ProgressSteps.forEach(ps => {
    const s = parseInt(ps.dataset.step);
    ps.classList.toggle('done',   s < step);
    ps.classList.toggle('active', s === step);
  });
}


/* ════════════════════════════════════════════════════
   4. TOAST NOTIFICATIONS
════════════════════════════════════════════════════ */
let toastTimer = null;

function showToast(message, duration = 3000) {
  const toast = $('toast');
  toast.textContent = message;
  toast.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, duration);
}


/* ════════════════════════════════════════════════════
   5. MODAL HELPERS
════════════════════════════════════════════════════ */

function showLoadingModal(text = 'Generating questions…') {
  $('modalLoadingText').textContent = text;
  $('modalSpinner').hidden  = false;
  $('modalConfirm').hidden  = true;
  $('modalOverlay').hidden  = false;
}

function showConfirmModal(title, body, onConfirm, onCancel) {
  $('modalTitle').textContent = title;
  $('modalBody').textContent  = body;
  $('modalSpinner').hidden    = true;
  $('modalConfirm').hidden    = false;
  $('modalOverlay').hidden    = false;

  $('modalConfirmBtn').onclick = () => {
    closeModal();
    onConfirm();
  };
  $('modalCancelBtn').onclick = () => {
    closeModal();
    if (onCancel) onCancel();
  };
}

function closeModal() {
  $('modalOverlay').hidden = true;
}


/* ════════════════════════════════════════════════════
   6. API LAYER
   All fetch calls centralised here.
   Falls back to simulation when Django is not running.
════════════════════════════════════════════════════ */

const API_BASE = '';   // Same-origin Django; change for CORS deployments

async function apiFetch(url, options = {}) {
  const defaults = {
    headers: { 'Content-Type': 'application/json' },
  };

  const res = await fetch(API_BASE + url, { ...defaults, ...options });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: `HTTP ${res.status}` }));
    throw new Error(err.message || `HTTP ${res.status}`);
  }
  return res.json();
}

/** Fetch subjects for a standard */
async function fetchSubjects(standard) {
  try {
    const data = await apiFetch(`/api/subjects/${standard}/`);
    return data.subjects;
  } catch {
    // Simulation fallback (for frontend-only demo)
    return simulateSubjects(standard);
  }
}

/** Generate a question set */
async function fetchQuestions(standard, subject, mode, numQuestions, studentName, studentEmail) {
  try {
    const data = await apiFetch('/api/generate/', {
      method: 'POST',
      body: JSON.stringify({
        standard, subject, mode, num_questions: numQuestions,
        student_name: studentName || '',
        student_email: studentEmail || '',
      }),
    });
    return data.payload;
  } catch {
    return simulateQuestions(standard, subject, mode, numQuestions);
  }
}

/** Submit MCQ answers */
async function submitMCQ(sessionId, answers) {
  try {
    const data = await apiFetch('/api/submit/mcq/', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, answers }),
    });
    return data;
  } catch {
    return simulateMCQResult(answers);
  }
}

/** Submit descriptive */
async function submitDescriptive(sessionId, textNotes, pdfFile) {
  try {
    const fd = new FormData();
    fd.append('session_id', sessionId);
    fd.append('text_notes', textNotes);
    if (pdfFile) fd.append('pdf_file', pdfFile);

    const res = await fetch(API_BASE + '/api/submit/descriptive/', {
      method: 'POST',
      body: fd,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  } catch {
    return {
      status: 'ok',
      message: 'Submission received. Your paper is under review.',
      submission_id: 'DEMO-' + Math.random().toString(36).slice(2, 10).toUpperCase(),
      submitted_at: new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }),
    };
  }
}


/* ════════════════════════════════════════════════════
   7. SIMULATION / DEMO DATA
   Used when Django backend is not running.
════════════════════════════════════════════════════ */

function simulateSubjects(standard) {
  const map = {
    '10': [
      { id: 'mathematics',    label: 'Mathematics',    icon: '📐' },
      { id: 'science',        label: 'Science',        icon: '🔬' },
      { id: 'social_science', label: 'Social Science', icon: '🌍' },
      { id: 'english',        label: 'English',        icon: '📖' },
    ],
    '11': [
      { id: 'mathematics', label: 'Mathematics', icon: '📐' },
      { id: 'physics',     label: 'Physics',     icon: '⚛️' },
      { id: 'chemistry',   label: 'Chemistry',   icon: '🧪' },
      { id: 'biology',     label: 'Biology',     icon: '🧬' },
    ],
    '12': [
      { id: 'mathematics', label: 'Mathematics', icon: '📐' },
      { id: 'physics',     label: 'Physics',     icon: '⚛️' },
      { id: 'chemistry',   label: 'Chemistry',   icon: '🧪' },
      { id: 'biology',     label: 'Biology',     icon: '🧬' },
    ],
  };
  return map[standard] || [];
}

const DEMO_FRAMES = [
  { tmpl: 'What is the definition of {kw}?',                        diff: 'easy',   bloom: 'recall' },
  { tmpl: 'Which statement about {kw} is correct?',                  diff: 'easy',   bloom: 'recall' },
  { tmpl: 'What is the primary function of {kw} in its context?',    diff: 'medium', bloom: 'understand' },
  { tmpl: 'Which of the following is NOT true about {kw}?',          diff: 'medium', bloom: 'understand' },
  { tmpl: 'In which scenario would {kw} be most applicable?',        diff: 'medium', bloom: 'apply' },
  { tmpl: 'What would be the consequence of the absence of {kw}?',   diff: 'hard',   bloom: 'analyse' },
  { tmpl: 'Which factor most significantly influences {kw}?',        diff: 'hard',   bloom: 'analyse' },
  { tmpl: 'Analyse the relationship between {kw} and {kw2}.',        diff: 'hard',   bloom: 'analyse' },
];

const DEMO_KEYWORDS = {
  physics:     ['velocity','acceleration','momentum','energy','force','inertia','wave','frequency','amplitude','thermodynamics','entropy','refraction','diffraction'],
  chemistry:   ['oxidation','reduction','electrolysis','catalyst','molarity','entropy','electrode','valence','isomer','polymer','hydrolysis','titration'],
  mathematics: ['polynomial','derivative','integral','matrix','determinant','vector','probability','permutation','sequence','binomial','logarithm'],
  biology:     ['photosynthesis','osmosis','diffusion','respiration','mitosis','meiosis','homeostasis','enzyme','chromosome','mutation','ecosystem'],
  science:     ['photosynthesis','refraction','electricity','corrosion','displacement','oxidation','neutralisation','magnet','momentum','catalyst'],
  social_science: ['federalism','democracy','nationalism','globalisation','resources','agriculture','poverty','sovereignty','constitution','legislature'],
  english:     ['metaphor','simile','alliteration','prose','poetry','grammar','syntax','theme','characterisation','narration'],
  mathematics_10: ['polynomial','trigonometry','probability','quadratic','coordinate','arithmetic','progression','theorem','circle','construction'],
};

function randItem(arr) { return arr[Math.floor(Math.random() * arr.length)]; }
function titleCase(s)  { return s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase()); }

function simulateQuestions(standard, subject, mode, n) {
  const kws  = DEMO_KEYWORDS[subject] || DEMO_KEYWORDS['physics'];
  const pool = [...kws];
  const qs   = [];
  const topics = ['Core Concepts','Applied Theory','Fundamentals','Advanced Analysis'];

  for (let i = 0; i < n && pool.length; i++) {
    const kw    = pool.splice(Math.floor(Math.random() * pool.length), 1)[0];
    const frame = randItem(DEMO_FRAMES);
    const kw2   = pool.length ? randItem(pool) : 'related concept';
    const text  = frame.tmpl
                    .replace('{kw}',  titleCase(kw))
                    .replace('{kw2}', titleCase(kw2));

    const q = {
      id:          i + 1,
      text,
      topic:       randItem(topics),
      difficulty:  frame.diff,
      bloom_level: frame.bloom,
    };

    if (mode === 'mcq') {
      const correct  = titleCase(kw);
      const opts     = [correct, titleCase(kw2), 'None of the above', 'All of the above']
                         .sort(() => Math.random() - .5);
      q.options      = opts;
      q.answer_index = opts.indexOf(correct);
    } else {
      q.marks = [3,5,8][Math.floor(Math.random()*3)];
    }
    qs.push(q);
  }

  return {
    session_id:    'DEMO-' + Math.random().toString(36).slice(2,10),
    standard,
    subject:       titleCase(subject),
    mode,
    total_marks:   mode === 'mcq' ? n : qs.reduce((a,q) => a + (q.marks||0), 0),
    timer_minutes: mode === 'mcq' ? Math.max(n * 2, 10) : Math.max(n * 5, 15),
    questions:     qs,
  };
}

function simulateMCQResult(answers) {
  const qs = AppState.questions;
  let correct = 0, wrong = 0, skipped = 0;
  const qr = qs.map(q => {
    const submitted = answers[String(q.id)];
    let status;
    if (submitted === undefined || submitted === null) { skipped++; status = 'skipped'; }
    else if (parseInt(submitted) === q.answer_index)   { correct++; status = 'correct'; }
    else                                               { wrong++;   status = 'wrong'; }
    return {
      id:             q.id,
      text:           q.text,
      topic:          q.topic,
      status,
      your_answer:    submitted != null ? q.options[parseInt(submitted)] : null,
      correct_answer: q.options[q.answer_index],
    };
  });

  const total = qs.length;
  const score = Math.round((correct / Math.max(total,1)) * 100 * 100) / 100;
  const grade = score>=90?'A+':score>=80?'A':score>=70?'B':score>=60?'C':score>=50?'D':'F';

  return { status:'ok', score, total, correct, wrong, skipped, question_results: qr, grade };
}


/* ════════════════════════════════════════════════════
   8. STEP RENDERERS
════════════════════════════════════════════════════ */

/* ─── VIEW 2 : Standard selection ────────────────── */
function initStandardView() {
  $$('.standard-card').forEach(card => {
    card.addEventListener('click', () => {
      AppState.standard = card.dataset.std;
      loadSubjectView(AppState.standard);
    });
    card.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') card.click();
    });
  });
}

/* ─── VIEW 3 : Subject selection ─────────────────── */
async function loadSubjectView(standard) {
  showView('subject', 3);
  $('selectedStdLabel').textContent = standard;

  const container = $('subjectCardsContainer');
  // Show shimmer while loading
  container.innerHTML = Array(4).fill('<div class="loading-shimmer"></div>').join('');

  const subjects = await fetchSubjects(standard);

  container.innerHTML = '';
  subjects.forEach(subj => {
    const btn = document.createElement('button');
    btn.className = 'subject-card';
    btn.setAttribute('aria-label', `Select ${subj.label}`);
    btn.dataset.subjId    = subj.id;
    btn.dataset.subjLabel = subj.label;
    btn.innerHTML = `
      <span class="subj-icon">${subj.icon}</span>
      <span class="subj-label">${subj.label}</span>
    `;
    btn.addEventListener('click', () => {
      AppState.subject      = subj.id;
      AppState.subjectLabel = subj.label;
      showView('mode', 4);
    });
    container.appendChild(btn);
  });
}

/* ─── VIEW 4 : Mode selection ────────────────────── */
function initModeView() {
  // Mode toggle
  $$('.mode-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      $$('.mode-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      AppState.mode = btn.dataset.mode;

      // Phase 3: contact info is only needed for descriptive mode,
      // since that's the only mode whose result gets delivered later.
      $('contactPanel').hidden = (AppState.mode !== 'descriptive');
    });
  });

  // Slider
  const slider  = $('qCountSlider');
  const display = $('qCountDisplay');
  slider.addEventListener('input', () => {
    AppState.numQuestions = parseInt(slider.value);
    display.textContent   = slider.value;
  });

  // Track contact field input live
  $('studentName').addEventListener('input', e => {
    AppState.studentName = e.target.value;
  });
  $('studentEmail').addEventListener('input', e => {
    AppState.studentEmail = e.target.value;
  });

  // Back
  $('backToSubject').addEventListener('click', () => {
    loadSubjectView(AppState.standard);
  });

  // Start exam
  $('btnStartExam').addEventListener('click', startExam);
}

/* ─── START EXAM ─────────────────────────────────── */
async function startExam() {
  // Phase 3: descriptive mode requires name + email before proceeding,
  // since results can't be delivered anywhere without them.
  if (AppState.mode === 'descriptive') {
    const name  = AppState.studentName.trim();
    const email = AppState.studentEmail.trim();

    if (!name) {
      showToast('Please enter your name before starting.');
      $('studentName').focus();
      return;
    }
    if (!email || !email.includes('@')) {
      showToast('Please enter a valid email before starting.');
      $('studentEmail').focus();
      return;
    }
  }

  showLoadingModal('Building your question set…');

  try {
    const payload = await fetchQuestions(
      AppState.standard,
      AppState.subject,
      AppState.mode,
      AppState.numQuestions,
      AppState.studentName,
      AppState.studentEmail
    );

    AppState.sessionId    = payload.session_id;
    AppState.questions    = payload.questions;
    AppState.timerMinutes = payload.timer_minutes;
    AppState.answers      = {};
    AppState.skipped      = new Set();
    AppState.currentQIndex = 0;

    closeModal();

    if (AppState.mode === 'mcq') {
      renderMCQView();
    } else {
      renderDescriptiveView();
    }

  } catch (err) {
    closeModal();
    showToast('Failed to load questions. Please try again.');
    console.error(err);
  }
}


/* ════════════════════════════════════════════════════
   9. MCQ VIEW
════════════════════════════════════════════════════ */

function renderMCQView() {
  $('mcqSubjectLabel').textContent = `${AppState.subjectLabel} · Class ${AppState.standard}`;
  showView('mcq', 5);

  buildPalette();
  renderQuestion(0);
  startTimer(
    AppState.timerMinutes,
    $('timerDisplay'),
    $('timerBox'),
    handleMCQTimeUp
  );
}

/** Called automatically when the MCQ timer hits zero. */
function handleMCQTimeUp() {
  showToast('Time up! Auto-submitting…');
  setTimeout(doSubmitMCQ, 1000);
}

/** Build the question palette buttons */
function buildPalette() {
  const grid = $('paletteGrid');
  grid.innerHTML = '';
  AppState.questions.forEach((q, idx) => {
    const btn = document.createElement('button');
    btn.className   = 'palette-btn';
    btn.textContent = idx + 1;
    btn.setAttribute('aria-label', `Go to question ${idx + 1}`);
    btn.addEventListener('click', () => renderQuestion(idx));
    btn.id = `palBtn-${idx}`;
    grid.appendChild(btn);
  });
  updatePalette();
}

function updatePalette() {
  AppState.questions.forEach((q, idx) => {
    const btn = $(`palBtn-${idx}`);
    if (!btn) return;
    btn.className = 'palette-btn';
    if (idx === AppState.currentQIndex)               btn.classList.add('current');
    else if (AppState.answers[q.id] !== undefined)    btn.classList.add('answered');
    else if (AppState.skipped.has(q.id))              btn.classList.add('skipped');
  });
}

/** Render a single MCQ question */
function renderQuestion(idx) {
  AppState.currentQIndex = idx;
  const q = AppState.questions[idx];
  if (!q) return;

  $('qNumber').textContent = `Q${q.id}`;
  $('qTopic').textContent  = q.topic || '';
  $('qDiff').textContent   = (q.difficulty || '').toUpperCase();
  $('qText').textContent   = q.text;

  const group = $('optionsGroup');
  group.innerHTML = '';

  const letters = ['A','B','C','D'];
  q.options.forEach((opt, i) => {
    const id    = `opt-${q.id}-${i}`;
    const label = document.createElement('label');
    label.className = 'option-label';
    label.htmlFor   = id;

    const radio = document.createElement('input');
    radio.type    = 'radio';
    radio.name    = `q-${q.id}`;
    radio.id      = id;
    radio.value   = i;
    radio.checked = AppState.answers[q.id] === i;

    radio.addEventListener('change', () => {
      AppState.answers[q.id] = i;
      AppState.skipped.delete(q.id);
      // Highlight selected label
      group.querySelectorAll('.option-label').forEach(l => l.classList.remove('selected'));
      label.classList.add('selected');
      updatePalette();
    });

    if (AppState.answers[q.id] === i) label.classList.add('selected');

    label.innerHTML = `
      <span class="option-letter">${letters[i]}</span>
      <span class="option-text">${opt}</span>
    `;
    label.prepend(radio);
    group.appendChild(label);
  });

  // Nav button states
  $('btnPrevQ').disabled = idx === 0;
  $('btnNextQ').disabled = idx === AppState.questions.length - 1;

  updatePalette();
}

function initMCQNav() {
  $('btnPrevQ').addEventListener('click', () => {
    if (AppState.currentQIndex > 0) renderQuestion(AppState.currentQIndex - 1);
  });

  $('btnNextQ').addEventListener('click', () => {
    if (AppState.currentQIndex < AppState.questions.length - 1)
      renderQuestion(AppState.currentQIndex + 1);
  });

  $('btnSkipQ').addEventListener('click', () => {
    const q = AppState.questions[AppState.currentQIndex];
    AppState.skipped.add(q.id);
    delete AppState.answers[q.id];
    updatePalette();
    if (AppState.currentQIndex < AppState.questions.length - 1)
      renderQuestion(AppState.currentQIndex + 1);
    else
      showToast('All questions reviewed. You can now submit.');
  });

  $('btnSubmitMCQ').addEventListener('click', handleMCQSubmit);
}

async function handleMCQSubmit() {
  const unanswered = AppState.questions.filter(q =>
    AppState.answers[q.id] === undefined
  ).length;

  if (unanswered > 0) {
    showConfirmModal(
      'Submit Test?',
      `You have ${unanswered} unanswered question${unanswered > 1 ? 's' : ''}. Submit anyway?`,
      doSubmitMCQ
    );
  } else {
    doSubmitMCQ();
  }
}

async function doSubmitMCQ() {
  stopTimer();
  showLoadingModal('Scoring your answers…');

  // Convert answers to string keys for API
  const answersPayload = {};
  Object.entries(AppState.answers).forEach(([k, v]) => {
    answersPayload[String(k)] = v;
  });

  try {
    const result = await submitMCQ(AppState.sessionId, answersPayload);
    closeModal();
    AppState.scoreData = result;
    renderMCQResult(result);
  } catch (err) {
    closeModal();
    showToast('Submission failed. Please try again.');
    console.error(err);
  }
}


/* ════════════════════════════════════════════════════
   10. TIMER (generic — used by both MCQ and Descriptive)
════════════════════════════════════════════════════ */

let timerBoxEl     = null;   // current timer box DOM element (for warning/danger classes)
let timerDisplayEl = null;   // current timer text DOM element

/**
 * Start a countdown timer.
 * @param {number} minutes    - duration of the timer
 * @param {HTMLElement} displayEl - element that shows MM:SS
 * @param {HTMLElement} boxEl     - wrapping element that gets warning/danger classes
 * @param {Function} onExpire     - called once when the timer hits zero
 */
function startTimer(minutes, displayEl, boxEl, onExpire) {
  stopTimer();
  timerSeconds   = minutes * 60;
  timerDisplayEl = displayEl;
  timerBoxEl     = boxEl;
  boxEl.classList.remove('warning', 'danger');
  updateTimerDisplay();

  timerInterval = setInterval(() => {
    timerSeconds--;
    updateTimerDisplay();

    if (timerSeconds <= 60) {
      boxEl.classList.add('danger');
      boxEl.classList.remove('warning');
    } else if (timerSeconds <= 300) {
      boxEl.classList.add('warning');
    }

    if (timerSeconds <= 0) {
      stopTimer();
      onExpire();
    }
  }, 1000);
}

function stopTimer() {
  if (timerInterval) { clearInterval(timerInterval); timerInterval = null; }
}

function updateTimerDisplay() {
  const m = String(Math.floor(timerSeconds / 60)).padStart(2, '0');
  const s = String(timerSeconds % 60).padStart(2, '0');
  if (timerDisplayEl) timerDisplayEl.textContent = `${m}:${s}`;
}

/** Human-readable remaining time, e.g. "4m 12s" — used in confirm dialogs. */
function formatTimeRemaining(totalSeconds) {
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return `${m}m ${s}s`;
}


/* ════════════════════════════════════════════════════
   11. DESCRIPTIVE VIEW
   Two-stage flow:
     Stage 1 — Writing stage: questions + notes, timed
     Stage 2 — Upload stage: PDF upload, shown after
               timer expires OR student clicks Finish
════════════════════════════════════════════════════ */

function renderDescriptiveView() {
  $('descSubjectLabel').textContent = `${AppState.subjectLabel} · Class ${AppState.standard}`;
  showView('descriptive', 5);

  // Always start fresh at Stage 1 (writing)
  AppState.descStage = 1;
  $('descStage1').hidden = false;
  $('descStage2').hidden = true;
  $('descStageTag').textContent = 'Descriptive · Writing Stage';
  $('descTimerBox').hidden = false;

  const list = $('descQuestionList');
  list.innerHTML = '';
  AppState.questions.forEach(q => {
    const card = document.createElement('div');
    card.className = 'desc-q-card';
    card.innerHTML = `
      <div class="desc-q-header">
        <span class="desc-q-num">Q${q.id}</span>
        <span class="badge q-topic">${q.topic || ''}</span>
        <span class="badge q-diff">${(q.difficulty||'').toUpperCase()}</span>
        <span class="marks-badge">${q.marks || 5} Marks</span>
      </div>
      <p class="desc-q-text">${q.text}</p>
    `;
    list.appendChild(card);
  });

  startTimer(
    AppState.timerMinutes,
    $('descTimerDisplay'),
    $('descTimerBox'),
    handleDescriptiveTimeUp
  );
}

/** Called automatically when the writing-stage timer hits zero. */
function handleDescriptiveTimeUp() {
  showToast('Writing time is over! Please upload your answer sheet.');
  goToUploadStage();
}

/** Transition from Stage 1 (writing) to Stage 2 (upload). */
function goToUploadStage() {
  stopTimer();
  AppState.descStage = 2;
  $('descStage1').hidden = true;
  $('descStage2').hidden = false;
  $('descStageTag').textContent = 'Descriptive · Upload Stage';
  $('descTimerBox').hidden = true;

  // Show the email confirmation bar if we have the student's email,
  // so they know exactly where their result will arrive after review.
  const email = AppState.studentEmail.trim();
  if (email) {
    $('emailConfirmAddress').textContent = email;
    $('emailConfirmBar').hidden = false;
  } else {
    $('emailConfirmBar').hidden = true;
  }
}

/** Wire up the "Finish & Upload" button with an early-finish confirmation. */
function initFinishWriting() {
  $('btnFinishWriting').addEventListener('click', () => {
    const totalSeconds   = AppState.timerMinutes * 60;
    const remainingRatio = totalSeconds > 0 ? timerSeconds / totalSeconds : 0;

    // Only nag with a confirmation if there's meaningful time left (>15%)
    if (remainingRatio > 0.15) {
      showConfirmModal(
        'Finish Writing Early?',
        `You still have ${formatTimeRemaining(timerSeconds)} remaining. ` +
        `Move to the upload stage now? You won't be able to come back to the questions.`,
        goToUploadStage
      );
    } else {
      goToUploadStage();
    }
  });
}

function initDescSubmit() {
  $('btnSubmitDesc').addEventListener('click', async () => {
    if (!AppState.uploadedFile) {
      showToast('Please upload your answer sheet PDF before submitting.');
      return;
    }

    showConfirmModal(
      'Submit Test?',
      'This will send your answer sheet and notes for evaluation. You cannot edit after submission.',
      async () => {
        // Show a realistic message — typed PDFs evaluate in a few
        // seconds, but handwritten/scanned PDFs can take up to 60
        // seconds while OCR reads the pages. The student should know
        // this so they don't think the page has crashed.
        showLoadingModal(
          'Evaluating your paper… ' +
          'This may take up to 60 seconds for handwritten submissions. ' +
          'Please do not close this tab.'
        );
        const notes = $('textNotes').value;
        try {
          const result = await submitDescriptive(
            AppState.sessionId,
            notes,
            AppState.uploadedFile
          );
          closeModal();
          AppState.submissionData = result;
          renderDescResult(result);
        } catch (err) {
          closeModal();
          showToast('Submission failed. Please try again.');
          console.error(err);
        }
      }
    );
  });
}

function initDropZone() {
  const zone   = $('dropZone');
  const input  = $('pdfInput');
  const browse = $('dropBrowse');

  browse.addEventListener('click', () => input.click());
  zone.addEventListener('click', (e) => {
    if (e.target !== browse) input.click();
  });
  zone.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ') input.click();
  });

  input.addEventListener('change', () => {
    if (input.files[0]) handleFileSelect(input.files[0]);
  });

  zone.addEventListener('dragover',  e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', ()  => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    const file = e.dataTransfer?.files?.[0];
    if (file) handleFileSelect(file);
  });

  $('fileRemove').addEventListener('click', () => {
    AppState.uploadedFile = null;
    input.value = '';
    $('filePreview').hidden = true;
    $('dropZone').hidden    = false;
  });
}

function handleFileSelect(file) {
  if (!file.name.endsWith('.pdf') && file.type !== 'application/pdf') {
    showToast('Only PDF files are accepted.');
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    showToast('File must be under 10 MB.');
    return;
  }
  AppState.uploadedFile = file;
  $('fileName').textContent  = file.name;
  $('filePreview').hidden    = false;
  $('dropZone').hidden       = true;
}


/* ════════════════════════════════════════════════════
   12. RESULT VIEWS
════════════════════════════════════════════════════ */

function renderMCQResult(data) {
  showView('resultMcq', 6);

  // ── Top bar ──────────────────────────────────────────────
  $('resultSubjectTag').textContent =
    `${AppState.subjectLabel} · Class ${AppState.standard}`;
  $('resultTimestamp').textContent =
    new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });

  // ── Stats ─────────────────────────────────────────────────
  $('scorePct').textContent   = data.score.toFixed(1) + '%';
  $('scoreGrade').textContent = data.grade;
  $('rsCorrect').textContent  = data.correct;
  $('rsWrong').textContent    = data.wrong;
  $('rsSkipped').textContent  = data.skipped;
  $('rsTotal').textContent    = data.total;

  // ── Title + subtitle ──────────────────────────────────────
  const [emoji, msg] =
    data.score >= 90 ? ['🏆', 'Outstanding performance!'] :
    data.score >= 80 ? ['🎉', 'Excellent work!'] :
    data.score >= 60 ? ['👍', 'Good effort, keep it up!'] :
    data.score >= 40 ? ['📚', 'Keep practising — you can do it!'] :
                       ['💪', 'Review the topics and retry!'];
  $('resultTitle').textContent    = `${emoji} ${msg}`;
  $('resultSubtitle').textContent =
    `${data.correct} of ${data.total} questions answered correctly.`;

  // ── Score ring animation ──────────────────────────────────
  const circumference = 2 * Math.PI * 52;
  const offset = circumference - (data.score / 100) * circumference;
  requestAnimationFrame(() => {
    $('ringFill').style.strokeDashoffset = offset;
  });
  $('ringFill').style.stroke =
    data.score >= 80 ? '#22C55E' :
    data.score >= 60 ? '#14B8A6' :
    data.score >= 40 ? '#F59E0B' : '#EF4444';

  // ── Performance bar ───────────────────────────────────────
  const total = Math.max(data.total, 1);
  requestAnimationFrame(() => {
    $('perfBarCorrect').style.width = (data.correct / total * 100) + '%';
    $('perfBarWrong').style.width   = (data.wrong   / total * 100) + '%';
    $('perfBarSkipped').style.width = (data.skipped / total * 100) + '%';
  });

  // ── Topic-wise accuracy bars ──────────────────────────────
  // Group question_results by topic and compute per-topic accuracy
  const topicMap = {};
  (data.question_results || []).forEach(qr => {
    const t = qr.topic || 'General';
    if (!topicMap[t]) topicMap[t] = { correct: 0, total: 0 };
    topicMap[t].total++;
    if (qr.status === 'correct') topicMap[t].correct++;
  });

  const topicBars = $('topicBars');
  topicBars.innerHTML = '';
  Object.entries(topicMap).forEach(([topic, stats]) => {
    const pct = Math.round((stats.correct / stats.total) * 100);
    const colour = pct >= 80 ? '#22C55E' : pct >= 60 ? '#14B8A6' :
                   pct >= 40 ? '#F59E0B' : '#EF4444';
    const row = document.createElement('div');
    row.className = 'topic-bar-row';
    row.innerHTML = `
      <span class="topic-bar-label" title="${topic}">${topic}</span>
      <div class="topic-bar-track">
        <div class="topic-bar-fill" data-pct="${pct}"
             style="background:${colour}"></div>
      </div>
      <span class="topic-bar-pct">${pct}%</span>
    `;
    topicBars.appendChild(row);
  });

  // Animate topic bars after a brief delay so the page settle first
  setTimeout(() => {
    topicBars.querySelectorAll('.topic-bar-fill').forEach(bar => {
      bar.style.width = bar.dataset.pct + '%';
    });
  }, 200);

  // ── Question review list ──────────────────────────────────
  const list = $('breakdownList');
  list.innerHTML = '';
  (data.question_results || []).forEach(qr => {
    const item = document.createElement('div');
    item.className = `breakdown-item ${qr.status}`;
    item.dataset.status = qr.status;

    const icon = qr.status === 'correct' ? '✓' :
                 qr.status === 'wrong'   ? '✗' : '—';

    item.innerHTML = `
      <div class="breakdown-status ${qr.status}">${icon}</div>
      <div style="flex:1">
        <div class="breakdown-qtext">${qr.text}</div>
        <div class="breakdown-answer">
          ${qr.status === 'correct'
            ? `<span class="answer-correct">✓ ${qr.correct_answer}</span>`
            : qr.status === 'wrong'
              ? `<span class="answer-wrong">✗ Yours: ${qr.your_answer || '—'}</span>
                 &nbsp;·&nbsp;
                 <span class="answer-correct">✓ ${qr.correct_answer}</span>`
              : `<span>Skipped — Correct: ${qr.correct_answer}</span>`
          }
        </div>
      </div>
    `;
    list.appendChild(item);
  });

  // ── Filter buttons ────────────────────────────────────────
  $$('.filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      $$('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const filter = btn.dataset.filter;
      list.querySelectorAll('.breakdown-item').forEach(item => {
        item.classList.toggle(
          'hidden-item',
          filter !== 'all' && item.dataset.status !== filter
        );
      });
    });
  });
}


function renderDescResult(data) {
  showView('resultDesc', 6);

  const sid = data.submission_id || AppState.sessionId || '—';

  // ── Submission info table ─────────────────────────────────
  const info = $('submissionInfo');
  const rows = [
    ['Submission ID', sid],
    ['Subject',       `${AppState.subjectLabel} · Class ${AppState.standard}`],
    ['Submitted At',  data.submitted_at || new Date().toLocaleString()],
    ['Status',        data.status === 'evaluated'         ? '✅ Auto-Evaluated' :
                      data.status === 'flagged_for_review' ? '⚠ Flagged for Review' :
                                                             '⏳ Pending Review'],
  ];
  info.innerHTML = rows.map(([k, v]) =>
    `<span class="si-key">${k}</span><span class="si-val">${v}</span>`
  ).join('');

  // ── Auto-evaluation block ─────────────────────────────────
  const evalData = data.evaluation;
  if (evalData) {
    $('aeScore').textContent = `${evalData.score}/${evalData.total}`;
    $('aeGrade').textContent = evalData.grade;
    $('aePct').textContent   = evalData.percentage.toFixed(1) + '%';
    $('autoEvalNote').textContent =
      evalData.needs_review ? 'Flagged — teacher will verify' : 'Auto-scored';
    $('autoEvalBlock').hidden = false;
  } else {
    $('autoEvalBlock').hidden = true;
  }

  // ── Flagged notice ────────────────────────────────────────
  $('flaggedNotice').hidden = data.status !== 'flagged_for_review';

  // ── Status icon — changes colour by outcome ───────────────
  $('submittedIcon').textContent =
    data.status === 'evaluated'          ? '✅' :
    data.status === 'flagged_for_review'  ? '⚠️' : '📨';

  // ── Title + body ──────────────────────────────────────────
  $('submittedTitle').textContent =
    data.status === 'evaluated'
      ? 'Paper Evaluated!'
      : 'Submission Successful!';
  $('submittedBody').textContent =
    data.status === 'evaluated'
      ? 'Your paper was automatically evaluated. A result summary is shown below.'
      : data.status === 'flagged_for_review'
        ? 'Your paper scored below our confidence threshold. A teacher will review it and send the final verified result.'
        : 'Your paper has been received and is pending review by your teacher.';

  // ── Email delivery notice ─────────────────────────────────
  const email = AppState.studentEmail;
  if (email) {
    $('deliveryText').textContent =
      `Your verified result will be sent to ${email} once reviewed.`;
    $('deliveryNotice').hidden = false;
  } else {
    $('deliveryNotice').hidden = true;
  }

  $('btnNewTestDesc').addEventListener('click', resetApp);
}


/* ════════════════════════════════════════════════════
   13. RESET
════════════════════════════════════════════════════ */

function resetApp() {
  stopTimer();
  Object.assign(AppState, {
    step: 1, standard: null, subject: null, subjectLabel: null,
    mode: 'mcq', numQuestions: 10, sessionId: null, questions: [],
    timerMinutes: 30, currentQIndex: 0, answers: {}, skipped: new Set(),
    uploadedFile: null, scoreData: null, submissionData: null,
    descStage: 1, studentName: '', studentEmail: '',
  });

  // Reset mode toggle UI
  $$('.mode-btn').forEach(b => b.classList.remove('active'));
  document.querySelector('[data-mode="mcq"]').classList.add('active');
  $('qCountSlider').value = 10;
  $('qCountDisplay').textContent = '10';
  $('textNotes').value = '';
  AppState.uploadedFile = null;

  // Reset contact panel (hidden by default — MCQ is the default mode)
  $('contactPanel').hidden = true;
  $('studentName').value   = '';
  $('studentEmail').value  = '';

  // Reset descriptive two-stage UI back to Stage 1
  $('descStage1').hidden = false;
  $('descStage2').hidden = true;
  $('descTimerBox').hidden = false;
  $('filePreview').hidden = true;
  $('dropZone').hidden    = false;
  $('pdfInput').value     = '';
  $('emailConfirmBar').hidden = true;
  $('emailConfirmAddress').textContent = '';

  showView('welcome', 1);
}


/* ════════════════════════════════════════════════════
   14. INITIALISATION
════════════════════════════════════════════════════ */

function init() {
  // Welcome → Standard
  $('btnGetStarted').addEventListener('click', () => showView('standard', 2));

  // Standard cards
  initStandardView();

  // Back from subject to standard
  $('backToStandard').addEventListener('click', () => showView('standard', 2));

  // Mode view
  initModeView();

  // MCQ nav
  initMCQNav();

  // Descriptive: Finish Writing → Upload stage transition
  initFinishWriting();

  // Descriptive: PDF drag-and-drop (bound once — DOM elements persist across retakes)
  initDropZone();

  // Descriptive submit
  initDescSubmit();

  // Result → retake
  $('btnRetakeTest').addEventListener('click', resetApp);

  // Close modal on overlay click (only for confirm, not loading)
  $('modalOverlay').addEventListener('click', e => {
    if (e.target === $('modalOverlay') && !$('modalSpinner').hidden) return;
    // Only close if confirm dialog is showing
    if (!$('modalConfirm').hidden) closeModal();
  });

  // Keyboard: close modal with Escape
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('modalOverlay').hidden && !$('modalSpinner').hidden === false) {
      closeModal();
    }
  });

  // Start on welcome
  showView('welcome', 1);
}

document.addEventListener('DOMContentLoaded', init);
