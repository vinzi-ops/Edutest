/**
 * app.js — EduProbe SPA Controller
 * ──────────────────────────────────
 * Pure vanilla JavaScript. No frameworks, no dependencies.
 *
 * Architecture: Single global App object acting as a state machine.
 * State flows:  welcome → standard → subject → mode → questions → results
 *
 * All API calls hit the Django backend.
 * A simulation fallback activates automatically if the API is unreachable,
 * allowing the frontend to be demoed without a running server.
 */

'use strict';

/* ── Utility helpers ─────────────────────────────────────────────────────── */
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  });
  children.forEach(c => node.append(typeof c === 'string' ? document.createTextNode(c) : c));
  return node;
}

/* ── API Layer ───────────────────────────────────────────────────────────── */
const API_BASE = '/api/exam';

const API = {
  async getCatalogue() {
    try {
      const r = await fetch(`${API_BASE}/catalogue/`);
      if (!r.ok) throw new Error(r.statusText);
      return await r.json();
    } catch (e) {
      console.warn('Catalogue API unavailable, using simulation.', e.message);
      return API._simulateCatalogue();
    }
  },

  async generateQuestions(standard, subject, mode, count = 10) {
    try {
      const r = await fetch(`${API_BASE}/generate/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ standard, subject, mode, question_count: count }),
      });
      if (!r.ok) throw new Error(r.statusText);
      return await r.json();
    } catch (e) {
      console.warn('Generate API unavailable, using simulation.', e.message);
      return API._simulateQuestions(standard, subject, mode, count);
    }
  },

  async submitMCQ(examId, answers) {
    try {
      const r = await fetch(`${API_BASE}/submit/mcq/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ exam_id: examId, answers }),
      });
      if (!r.ok) throw new Error(r.statusText);
      return await r.json();
    } catch (e) {
      return API._simulateMCQResult(answers);
    }
  },

  async submitDescriptive(submissionId, answers) {
    try {
      const r = await fetch(`${API_BASE}/submit/descriptive/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ submission_id: submissionId, answers }),
      });
      if (!r.ok) throw new Error(r.statusText);
      return await r.json();
    } catch (e) {
      return { success: true, overall_status: 'pending', submission_id: submissionId };
    }
  },

  async uploadPDF(submissionId, file) {
    const form = new FormData();
    form.append('pdf_file', file);
    form.append('submission_id', submissionId);
    try {
      const r = await fetch(`${API_BASE}/upload/pdf/`, { method: 'POST', body: form });
      return await r.json();
    } catch (e) {
      return { success: true, message: 'Upload simulated (server offline).' };
    }
  },

  /* ── Simulation layer (works offline / during TL demos) ─────────────── */
  _simulateCatalogue() {
    return {
      success: true,
      standards: [
        { id: '10th', label: 'Class 10th', subjects: [
            { id: 'science',        label: 'Science',        icon: '🔬' },
            { id: 'mathematics',    label: 'Mathematics',    icon: '📐' },
            { id: 'social science', label: 'Social Science', icon: '🌍' },
            { id: 'english',        label: 'English',        icon: '📚' },
        ]},
        { id: '11th', label: 'Class 11th', subjects: [
            { id: 'physics',     label: 'Physics',     icon: '⚛️' },
            { id: 'chemistry',   label: 'Chemistry',   icon: '🧪' },
            { id: 'mathematics', label: 'Mathematics', icon: '📐' },
            { id: 'biology',     label: 'Biology',     icon: '🧬' },
        ]},
        { id: '12th', label: 'Class 12th', subjects: [
            { id: 'physics',     label: 'Physics',     icon: '⚛️' },
            { id: 'chemistry',   label: 'Chemistry',   icon: '🧪' },
            { id: 'mathematics', label: 'Mathematics', icon: '📐' },
            { id: 'biology',     label: 'Biology',     icon: '🧬' },
        ]},
      ],
    };
  },

  _simulateQuestions(standard, subject, mode, count) {
    const topics    = ['Core Concepts', 'Applied Principles', 'Analytical Problems'];
    const blooms    = ['remember', 'understand', 'apply', 'analyse'];
    const diffs     = ['easy', 'medium', 'hard'];
    const sampleOpts = [
      ['Photosynthesis', 'Respiration', 'Transpiration', 'Germination'],
      ['Newton's Law', 'Ohm's Law', 'Boyle's Law', 'Hooke's Law'],
      ['Nucleus', 'Mitochondria', 'Ribosome', 'Vacuole'],
      ['Oxidation', 'Reduction', 'Hydrolysis', 'Neutralisation'],
      ['DNA', 'RNA', 'Protein', 'Enzyme'],
      ['Kinetic Energy', 'Potential Energy', 'Thermal Energy', 'Chemical Energy'],
    ];
    const questions = [];
    for (let i = 1; i <= count; i++) {
      const opts = sampleOpts[i % sampleOpts.length];
      const correctIdx = Math.floor(Math.random() * 4);
      const diff = diffs[i % diffs.length];
      if (mode === 'mcq') {
        questions.push({
          id: `sim-q-${i}`, number: i, type: 'mcq',
          text: `[Simulated] What is the primary function of ${opts[0]} in ${subject}?`,
          options: [...opts],
          correct_index: correctIdx,
          topic: topics[i % topics.length],
          bloom_level: blooms[i % blooms.length],
          difficulty: diff,
          keywords_expected: [opts[0]],
          marks: 1,
        });
      } else {
        questions.push({
          id: `sim-q-${i}`, number: i, type: 'descriptive',
          text: `[Simulated] Describe the role of ${opts[0]} in detail, with examples and applications.`,
          bloom_level: blooms[i % blooms.length],
          difficulty: diff,
          keywords_expected: [opts[0], opts[1]],
          marks: diff === 'easy' ? 2 : diff === 'medium' ? 5 : 8,
          word_limit: diff === 'easy' ? 150 : 300,
        });
      }
    }
    return {
      success: true,
      exam_id: 'sim-' + Date.now(),
      standard, subject: subject.charAt(0).toUpperCase() + subject.slice(1),
      mode, total_questions: count,
      timer_seconds: mode === 'mcq' ? count * 90 : 3600,
      questions,
      metadata: {
        topics_covered: topics,
        engine_version: '1.0.0-simulation',
        evaluator: mode === 'descriptive' ? 'StubEvaluator-Phase1' : null,
      },
    };
  },

  _simulateMCQResult(answers) {
    let correct = 0, wrong = 0, unattempted = 0, totalMarks = 0;
    const detail = answers.map(a => {
      totalMarks += (a.marks || 1);
      if (a.selected_index === null || a.selected_index === undefined) {
        unattempted++;
        return { question_id: a.question_id, outcome: 'unattempted', earned_marks: 0 };
      } else if (a.selected_index === a.correct_index) {
        correct++;
        return { question_id: a.question_id, outcome: 'correct', earned_marks: a.marks || 1 };
      } else {
        wrong++;
        return { question_id: a.question_id, outcome: 'wrong', earned_marks: 0 };
      }
    });
    const score = detail.reduce((s, d) => s + d.earned_marks, 0);
    return {
      success: true, exam_id: 'sim',
      score, total: totalMarks,
      percentage: Math.round(score / totalMarks * 100),
      correct_count: correct, wrong_count: wrong, unattempted_count: unattempted,
      result_detail: detail,
    };
  },
};

/* ══════════════════════════════════════════════════════════════════════════════
   APP — Main State Machine
   ══════════════════════════════════════════════════════════════════════════════ */
const App = (() => {

  /* ── State ────────────────────────────────────────────────────────────── */
  const state = {
    standard:       null,   // '10th' | '11th' | '12th'
    subject:        null,   // 'science' | 'physics' | …
    subjectLabel:   null,
    mode:           null,   // 'mcq' | 'descriptive'
    examData:       null,   // full payload from API
    currentQ:       0,      // 0-based question index
    answers:        {},     // { [question_id]: { selected_index, text, pdf_file } }
    timerInterval:  null,
    timerSeconds:   0,
    submissionId:   null,
    catalogue:      null,
  };

  /* ── Toast ────────────────────────────────────────────────────────────── */
  let _toastTimer = null;
  function toast(msg, duration = 3000) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => t.classList.remove('show'), duration);
  }

  /* ── Loading ──────────────────────────────────────────────────────────── */
  function showLoading(text = 'Generating your questions…') {
    $('#loading-text').textContent = text;
    $('#loading-overlay').classList.add('active');
  }
  function hideLoading() {
    $('#loading-overlay').classList.remove('active');
  }

  /* ── View transitions ─────────────────────────────────────────────────── */
  function showView(id) {
    $$('.view').forEach(v => v.classList.remove('active'));
    $(`#${id}`).classList.add('active');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ── Breadcrumb ───────────────────────────────────────────────────────── */
  function updateBreadcrumb() {
    const crumb = $('#nav-breadcrumb');
    const parts = [];
    if (state.standard) parts.push(state.standard);
    if (state.subjectLabel) parts.push(state.subjectLabel);
    if (state.mode) parts.push(state.mode === 'mcq' ? 'MCQ' : 'Descriptive');
    crumb.innerHTML = parts.map((p, i) =>
      `<span>${p}</span>${i < parts.length - 1 ? '<span class="nav__sep">›</span>' : ''}`
    ).join('');
    $('#nav-home-btn').style.display = parts.length ? 'block' : 'none';
  }

  /* ── VIEW 1: Welcome ────────────────────────────────────────────────────── */
  async function goHome() {
    // Reset all state
    clearInterval(state.timerInterval);
    Object.assign(state, {
      standard: null, subject: null, subjectLabel: null, mode: null,
      examData: null, currentQ: 0, answers: {}, timerInterval: null,
      timerSeconds: 0, submissionId: null,
    });
    updateBreadcrumb();
    showView('view-welcome');
  }

  /* ── VIEW 2: Standard Select ─────────────────────────────────────────── */
  async function showStandardSelect() {
    showLoading('Loading catalogue…');
    if (!state.catalogue) {
      state.catalogue = await API.getCatalogue();
    }
    hideLoading();

    const container = $('#standard-cards');
    container.innerHTML = '';

    state.catalogue.standards.forEach(std => {
      const card = el('div', { class: 'sel-card', role: 'button', tabindex: '0',
        'aria-label': std.label,
        onclick: () => selectStandard(std),
        onkeydown: (e) => e.key === 'Enter' && selectStandard(std),
      },
        el('span', { class: 'sel-card__icon' }, '🎓'),
        el('div', {},
          el('div', { class: 'sel-card__title' }, std.label),
          el('div', { class: 'sel-card__sub' }, `${std.subjects.length} subjects available`),
        )
      );
      container.appendChild(card);
    });

    showView('view-standard');
    updateBreadcrumb();
  }

  function selectStandard(std) {
    state.standard = std.id;
    state._selectedStdData = std;
    updateBreadcrumb();
    showSubjectSelect(std);
  }

  /* ── VIEW 3: Subject Select ──────────────────────────────────────────── */
  function showSubjectSelect(std) {
    $('#subject-heading').textContent = `Subjects for ${std.label}`;
    const container = $('#subject-cards');
    container.innerHTML = '';

    std.subjects.forEach(subj => {
      const card = el('div', { class: 'sel-card', role: 'button', tabindex: '0',
        'aria-label': subj.label,
        onclick: () => selectSubject(subj),
        onkeydown: (e) => e.key === 'Enter' && selectSubject(subj),
      },
        el('span', { class: 'sel-card__icon' }, subj.icon),
        el('div', {},
          el('div', { class: 'sel-card__title' }, subj.label),
          el('div', { class: 'sel-card__sub' }, 'Tap to select'),
        )
      );
      container.appendChild(card);
    });

    showView('view-subject');
    updateBreadcrumb();
  }

  function selectSubject(subj) {
    state.subject = subj.id;
    state.subjectLabel = subj.label;
    updateBreadcrumb();
    showModeSelect();
  }

  /* ── VIEW 4: Mode Select ─────────────────────────────────────────────── */
  function showModeSelect() {
    showView('view-mode');
    updateBreadcrumb();
  }

  async function selectMode(mode) {
    state.mode = mode;
    updateBreadcrumb();
    await loadQuestions();
  }

  /* ── VIEW 5: Questions ───────────────────────────────────────────────── */
  async function loadQuestions() {
    const qCount = state.mode === 'descriptive' ? 5 : 10;
    showLoading(state.mode === 'mcq'
      ? 'Generating MCQ questions…'
      : 'Preparing descriptive questions…'
    );

    try {
      const data = await API.generateQuestions(
        state.standard, state.subject, state.mode, qCount
      );

      if (!data.success) throw new Error(data.error || 'Generation failed');

      state.examData = data;
      state.currentQ = 0;
      state.answers = {};
      state.submissionId = data.exam_id;

      hideLoading();
      renderQuestionView();
      startTimer(data.timer_seconds);
      showView('view-questions');
    } catch (err) {
      hideLoading();
      toast('❌ Failed to load questions. Please try again.');
      console.error(err);
    }
  }

  function renderQuestionView() {
    renderQuestion(state.currentQ);
    renderNavDots();
    updateProgress();
  }

  function renderQuestion(idx) {
    const questions = state.examData.questions;
    const q = questions[idx];
    const panel = $('#question-panel');

    // Update topbar
    $('#q-progress-text').textContent = `Question ${idx + 1} of ${questions.length}`;
    $('#q-topic-label').textContent = q.topic || '';

    // Build meta badges
    const meta = el('div', { class: 'question-card__meta' });
    if (q.difficulty) {
      meta.appendChild(el('span', { class: `q-badge q-badge--difficulty-${q.difficulty}` },
        q.difficulty.charAt(0).toUpperCase() + q.difficulty.slice(1)
      ));
    }
    if (q.bloom_level) {
      meta.appendChild(el('span', { class: 'q-badge q-badge--bloom' }, q.bloom_level));
    }
    meta.appendChild(el('span', { class: 'q-badge q-badge--marks' }, `${q.marks} mark${q.marks > 1 ? 's' : ''}`));

    const card = el('div', { class: 'question-card' },
      meta,
      el('div', { class: 'question-card__number' }, `Q${idx + 1}`),
      el('p', { class: 'question-card__text' }, q.text),
    );

    if (q.type === 'mcq') {
      card.appendChild(renderMCQOptions(q, idx));
    } else {
      card.appendChild(renderDescriptiveInput(q, idx));
    }

    panel.innerHTML = '';
    panel.appendChild(card);

    // Show / hide nav buttons and submit button
    const btnPrev = $('#btn-prev');
    const btnNext = $('#btn-next');
    const submitRow = $('#submit-row');

    btnPrev.disabled = idx === 0;
    const isLast = idx === questions.length - 1;
    btnNext.style.display = isLast ? 'none' : 'inline-flex';
    submitRow.style.display = isLast ? 'block' : 'none';
  }

  function renderMCQOptions(q, qIdx) {
    const saved = state.answers[q.id];
    const list = el('ul', { class: 'options-list' });

    const LETTERS = ['A', 'B', 'C', 'D'];
    q.options.forEach((opt, i) => {
      const inputId = `opt-${q.id}-${i}`;
      const input = el('input', {
        type: 'radio', class: 'option-radio',
        name: `q-${q.id}`, id: inputId, value: i,
      });
      if (saved !== undefined && saved.selected_index === i) {
        input.checked = true;
      }
      input.addEventListener('change', () => {
        state.answers[q.id] = {
          question_id: q.id,
          selected_index: i,
          correct_index: q.correct_index,
          marks: q.marks,
          keywords_expected: q.keywords_expected || [],
        };
        renderNavDots();
      });

      const label = el('label', { class: 'option-label', for: inputId },
        el('span', { class: 'option-letter' }, LETTERS[i]),
        document.createTextNode(opt)
      );

      const li = el('li', { class: 'option-item' }, input, label);
      list.appendChild(li);
    });

    return list;
  }

  function renderDescriptiveInput(q, qIdx) {
    const saved = state.answers[q.id] || {};
    const wrapper = el('div', {});

    // Text area
    const textarea = el('textarea', {
      class: 'desc-textarea',
      placeholder: `Write your answer here… (max ${q.word_limit || 300} words)`,
      'aria-label': 'Your answer',
    });
    textarea.value = saved.text || '';
    textarea.addEventListener('input', () => {
      if (!state.answers[q.id]) state.answers[q.id] = {};
      state.answers[q.id] = {
        ...state.answers[q.id],
        question_id: q.id,
        question_text: q.text,
        student_response: textarea.value,
        keywords_expected: q.keywords_expected || [],
        max_marks: q.marks,
      };
      renderNavDots();
    });

    const wordNote = el('div', { class: 'word-limit-note' },
      `Word limit: ${q.word_limit || 300}`
    );

    // PDF upload
    const fileInput = el('input', { type: 'file', accept: '.pdf', id: `pdf-${q.id}` });
    const uploadArea = el('div', { class: 'pdf-upload-area',
      onclick: () => fileInput.click(),
      role: 'button', tabindex: '0', 'aria-label': 'Upload PDF answer',
    },
      el('div', { class: 'pdf-upload-area__icon' }, '📄'),
      el('div', { class: 'pdf-upload-area__label' },
        el('strong', {}, 'Click to upload'), ' or drag & drop handwritten PDF'
      ),
      el('div', { class: 'pdf-upload-note' }, 'PDF only · Max 20 MB'),
    );

    const filenameEl = el('div', { class: 'pdf-filename' });
    if (saved.pdf_file) filenameEl.textContent = `✓ ${saved.pdf_file.name}`;

    fileInput.addEventListener('change', (e) => {
      const file = e.target.files[0];
      if (!file) return;
      if (!state.answers[q.id]) state.answers[q.id] = {};
      state.answers[q.id].pdf_file = file;
      filenameEl.textContent = `✓ ${file.name}`;
      renderNavDots();
    });

    // Drag-and-drop
    uploadArea.addEventListener('dragover', (e) => { e.preventDefault(); uploadArea.classList.add('dragover'); });
    uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('dragover'));
    uploadArea.addEventListener('drop', (e) => {
      e.preventDefault();
      uploadArea.classList.remove('dragover');
      const file = e.dataTransfer.files[0];
      if (file && file.type === 'application/pdf') {
        fileInput.files = e.dataTransfer.files;
        if (!state.answers[q.id]) state.answers[q.id] = {};
        state.answers[q.id].pdf_file = file;
        filenameEl.textContent = `✓ ${file.name}`;
        renderNavDots();
      } else {
        toast('⚠️ Only PDF files are accepted.');
      }
    });

    wrapper.append(textarea, wordNote, uploadArea, filenameEl, fileInput);
    return wrapper;
  }

  function renderNavDots() {
    const questions = state.examData.questions;
    const container = $('#nav-dots');
    container.innerHTML = '';

    questions.forEach((q, i) => {
      const isAnswered = state.answers[q.id] !== undefined && (
        state.answers[q.id].selected_index !== undefined ||
        state.answers[q.id].student_response ||
        state.answers[q.id].pdf_file
      );
      const dot = el('button', {
        class: `nav-dot ${i === state.currentQ ? 'current' : isAnswered ? 'answered' : 'unanswered'}`,
        title: `Question ${i + 1}`,
        'aria-label': `Jump to question ${i + 1}`,
        onclick: () => { state.currentQ = i; renderQuestion(i); renderNavDots(); updateProgress(); },
      });
      container.appendChild(dot);
    });
  }

  function updateProgress() {
    const total = state.examData.questions.length;
    const answered = Object.keys(state.answers).length;
    const pct = Math.round((answered / total) * 100);
    const fill = $('#progress-fill');
    fill.style.width = `${pct}%`;
    fill.parentElement.setAttribute('aria-valuenow', pct);
  }

  function prevQuestion() {
    if (state.currentQ > 0) {
      state.currentQ--;
      renderQuestion(state.currentQ);
      renderNavDots();
      updateProgress();
    }
  }

  function nextQuestion() {
    const questions = state.examData.questions;
    if (state.currentQ < questions.length - 1) {
      state.currentQ++;
      renderQuestion(state.currentQ);
      renderNavDots();
      updateProgress();
    }
  }

  /* ── Timer ─────────────────────────────────────────────────────────────── */
  function startTimer(seconds) {
    clearInterval(state.timerInterval);
    state.timerSeconds = seconds;
    _renderTimer();

    state.timerInterval = setInterval(() => {
      state.timerSeconds--;
      _renderTimer();
      if (state.timerSeconds <= 0) {
        clearInterval(state.timerInterval);
        toast('⏰ Time is up! Submitting your test…');
        setTimeout(submitTest, 1500);
      }
    }, 1000);
  }

  function _renderTimer() {
    const s = state.timerSeconds;
    const m = Math.floor(s / 60);
    const sec = s % 60;
    $('#timer-display').textContent =
      `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
    const timerEl = $('#exam-timer');
    if (s < 120) timerEl.classList.add('warning');
    else timerEl.classList.remove('warning');
  }

  /* ── Submit ─────────────────────────────────────────────────────────────── */
  async function submitTest() {
    clearInterval(state.timerInterval);
    const questions = state.examData.questions;

    if (state.mode === 'mcq') {
      await handleMCQSubmit(questions);
    } else {
      await handleDescriptiveSubmit(questions);
    }
  }

  async function handleMCQSubmit(questions) {
    showLoading('Scoring your test…');

    const answers = questions.map(q => ({
      question_id: q.id,
      selected_index: state.answers[q.id]?.selected_index ?? null,
      correct_index: q.correct_index,
      marks: q.marks || 1,
    }));

    const result = await API.submitMCQ(state.examData.exam_id, answers);
    hideLoading();
    showMCQResult(result, questions);
  }

  async function handleDescriptiveSubmit(questions) {
    showLoading('Submitting your answers…');

    // Upload PDFs first
    for (const q of questions) {
      const a = state.answers[q.id];
      if (a?.pdf_file) {
        await API.uploadPDF(state.submissionId, a.pdf_file);
      }
    }

    const answers = questions.map(q => ({
      question_id: q.id,
      question_text: q.text,
      student_response: state.answers[q.id]?.student_response || '',
      keywords_expected: q.keywords_expected || [],
      max_marks: q.marks || 5,
    }));

    await API.submitDescriptive(state.submissionId, answers);
    hideLoading();
    showDescriptiveResult(questions);
  }

  /* ── VIEW 6: Results ─────────────────────────────────────────────────── */
  function showMCQResult(result, questions) {
    $('#result-mcq').style.display = 'block';
    $('#result-descriptive').style.display = 'none';

    const pct = result.percentage || 0;
    const emoji = pct >= 80 ? '🏆' : pct >= 60 ? '🎉' : pct >= 40 ? '👍' : '📖';
    const title = pct >= 80 ? 'Excellent Work!' : pct >= 60 ? 'Well Done!' : pct >= 40 ? 'Good Attempt!' : 'Keep Practising!';

    $('#result-emoji').textContent = emoji;
    $('#result-title').textContent = title;
    $('#score-num').textContent = result.score;
    $('#score-total').textContent = result.total;
    $('#result-pct').textContent = `${pct}%`;

    $('#r-correct').textContent = result.correct_count;
    $('#r-wrong').textContent   = result.wrong_count;
    $('#r-skip').textContent    = result.unattempted_count;

    // Colour the result hero by performance
    const hero = $('#result-hero-banner');
    hero.style.background =
      pct >= 80 ? 'linear-gradient(135deg, #0f4c3a, #1a5a48)' :
      pct >= 60 ? 'linear-gradient(135deg, #1a2235, #253147)' :
      pct >= 40 ? 'linear-gradient(135deg, #2d1a00, #4a3000)' :
                  'linear-gradient(135deg, #1a0505, #330a0a)';

    // Topics section
    const topicsEl = $('#result-topics');
    topicsEl.innerHTML = '';
    if (state.examData?.metadata?.topics_covered?.length) {
      topicsEl.appendChild(el('h4', {}, 'Topics Covered'));
      const list = el('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;' });
      state.examData.metadata.topics_covered.forEach(t => {
        list.appendChild(el('span', {
          style: 'background:var(--surface);border:1px solid var(--border);border-radius:100px;padding:4px 12px;font-size:.78rem;color:var(--text-2);'
        }, t));
      });
      topicsEl.appendChild(list);
    }

    showView('view-results');
  }

  function showDescriptiveResult(questions) {
    $('#result-mcq').style.display = 'none';
    $('#result-descriptive').style.display = 'block';

    const now = new Date();
    const details = [
      { label: 'Submission ID', value: state.submissionId?.slice(0, 8).toUpperCase() || 'N/A' },
      { label: 'Standard',      value: state.standard },
      { label: 'Subject',       value: state.subjectLabel },
      { label: 'Questions',     value: questions.length },
      { label: 'Submitted At',  value: now.toLocaleString('en-IN') },
      { label: 'Status',        value: 'Pending Review' },
    ];

    const grid = $('#receipt-details');
    grid.innerHTML = '';
    details.forEach(d => {
      grid.appendChild(el('div', { class: 'receipt-row' },
        el('div', { class: 'receipt-row__label' }, d.label),
        el('div', { class: 'receipt-row__value' }, String(d.value)),
      ));
    });

    showView('view-results');
  }

  function downloadReceipt() {
    // In production, call a Django PDF-generation endpoint.
    // For now, generate a simple text receipt and download it.
    const lines = [
      'EduProbe — Descriptive Test Receipt',
      '═'.repeat(40),
      `Submission ID : ${(state.submissionId || '').slice(0, 8).toUpperCase()}`,
      `Standard      : ${state.standard}`,
      `Subject       : ${state.subjectLabel}`,
      `Exam Mode     : Descriptive`,
      `Submitted At  : ${new Date().toLocaleString('en-IN')}`,
      `Status        : Pending Teacher Review`,
      '─'.repeat(40),
      'Your answers have been received.',
      'Results will be published within 24 hours.',
      '─'.repeat(40),
      'Powered by EduProbe Platform v1.0',
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href = url;
    a.download = `EduProbe_Receipt_${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
    toast('✓ Receipt downloaded!');
  }

  function retakeTest() {
    // Keep standard/subject/mode, reload questions
    state.currentQ = 0;
    state.answers  = {};
    loadQuestions();
  }

  /* ── Public API ────────────────────────────────────────────────────────── */
  return {
    goHome,
    showStandardSelect,
    selectMode,
    prevQuestion,
    nextQuestion,
    submitTest,
    downloadReceipt,
    retakeTest,
  };

})();

/* ── Boot ─────────────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  // Show home screen
  document.getElementById('view-welcome').classList.add('active');
});
