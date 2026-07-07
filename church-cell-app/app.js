import { db } from "./firebase-init.js";
import { getCurrentUid } from "./auth-gate.js";
import { openExportModal } from "./export-card.js";
import {
  collection,
  addDoc,
  updateDoc,
  deleteDoc,
  doc,
  onSnapshot,
  query,
  orderBy,
  serverTimestamp,
  arrayUnion,
  arrayRemove,
} from "https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js";

// ---------- tabs ----------
const tabButtons = document.querySelectorAll(".tab-btn");
const tabPanels = document.querySelectorAll(".tab-panel");
tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    tabButtons.forEach((b) => b.classList.remove("active"));
    tabPanels.forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// ---------- modals: close on backdrop click or close button ----------
document.querySelectorAll(".modal").forEach((modal) => {
  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.hidden = true;
  });
});
document.querySelectorAll("[data-close-modal]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById(btn.dataset.closeModal).hidden = true;
  });
});

let listenersStarted = false;
window.addEventListener("app:unlocked", () => {
  if (listenersStarted) return;
  listenersStarted = true;
  startPrayerListener();
  startSermonListener();
  startLessonListener();
});

// ---------- helpers ----------
function escapeHtml(str) {
  return (str || "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

function formatDate(ts) {
  if (!ts) return "";
  const d = ts.toDate ? ts.toDate() : new Date(ts);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

// ---------- Prayer requests ----------
const prayerForm = document.getElementById("prayer-form");
const prayerTextInput = document.getElementById("prayer-text");
const prayerNameInput = document.getElementById("prayer-name");
const prayerAnonInput = document.getElementById("prayer-anon");
const prayerList = document.getElementById("prayer-list");
const prayerEmpty = document.getElementById("prayer-empty");
let prayerFilter = "active";
let prayerItems = [];

document.querySelectorAll(".filter-row .chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.querySelectorAll(".filter-row .chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    prayerFilter = chip.dataset.filter;
    renderPrayerList();
  });
});

function startPrayerListener() {
  const q = query(collection(db, "prayer_requests"), orderBy("createdAt", "desc"));
  onSnapshot(
    q,
    (snap) => {
      prayerItems = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      renderPrayerList();
    },
    (err) => console.error("prayer listener error", err)
  );
}

function renderPrayerList() {
  const uid = getCurrentUid();
  const filtered = prayerItems.filter((item) => (prayerFilter === "answered" ? item.answered : !item.answered));
  prayerEmpty.hidden = filtered.length > 0;
  prayerList.innerHTML = filtered
    .map((item) => {
      const isPraying = (item.prayingUids || []).includes(uid);
      const prayingCount = (item.prayingUids || []).length;
      const isAuthor = item.authorUid === uid;
      const displayName = item.name ? escapeHtml(item.name) : "Anonymous";
      return `
        <li class="item-card ${item.answered ? "answered" : ""}" data-id="${item.id}">
          <div class="item-meta">
            <span>${displayName}</span>
            <span>${formatDate(item.createdAt)}</span>
          </div>
          <div class="item-text">${escapeHtml(item.text)}</div>
          <div class="item-actions">
            <button class="pill-btn ${isPraying ? "active" : ""}" data-action="pray" data-id="${item.id}">🙏 Praying (${prayingCount})</button>
            ${
              item.answered
                ? `<span class="pill-btn answered-pill">✓ Answered</span><button class="pill-btn" data-action="share-prayer" data-id="${item.id}">📤 Share</button>`
                : `<button class="pill-btn" data-action="mark-answered" data-id="${item.id}">Mark Answered</button>`
            }
            ${isAuthor ? `<button class="pill-btn ghost" data-action="delete-prayer" data-id="${item.id}">Delete</button>` : ""}
          </div>
        </li>
      `;
    })
    .join("");
}

prayerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const uid = getCurrentUid();
  if (!uid) return;
  const text = prayerTextInput.value.trim();
  if (!text) return;
  const anon = prayerAnonInput.checked;
  const name = anon ? null : prayerNameInput.value.trim() || null;
  try {
    await addDoc(collection(db, "prayer_requests"), {
      text,
      name,
      authorUid: uid,
      createdAt: serverTimestamp(),
      answered: false,
      answeredAt: null,
      prayingUids: [],
    });
    prayerForm.reset();
  } catch (err) {
    console.error("post prayer failed", err);
    alert("Could not post your prayer request. Please try again.");
  }
});

prayerList.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = btn.dataset.id;
  const item = prayerItems.find((p) => p.id === id);
  const uid = getCurrentUid();
  if (!item || !uid) return;

  if (btn.dataset.action === "pray") {
    const isPraying = (item.prayingUids || []).includes(uid);
    try {
      await updateDoc(doc(db, "prayer_requests", id), {
        prayingUids: isPraying ? arrayRemove(uid) : arrayUnion(uid),
      });
    } catch (err) {
      console.error("toggle praying failed", err);
    }
  } else if (btn.dataset.action === "mark-answered") {
    try {
      await updateDoc(doc(db, "prayer_requests", id), {
        answered: true,
        answeredAt: serverTimestamp(),
      });
    } catch (err) {
      console.error("mark answered failed", err);
    }
  } else if (btn.dataset.action === "delete-prayer") {
    if (!confirm("Delete this prayer request?")) return;
    try {
      await deleteDoc(doc(db, "prayer_requests", id));
    } catch (err) {
      console.error("delete prayer failed", err);
    }
  } else if (btn.dataset.action === "share-prayer") {
    openExportModal({
      kind: "prayer",
      title: "Answered Prayer",
      subtitle: item.name ? `Shared by ${item.name}` : "Shared anonymously",
      body: item.text,
      footer: formatDate(item.answeredAt || item.createdAt),
    });
  }
});

// ---------- Sermon notes ----------
const sermonModal = document.getElementById("sermon-modal");
const sermonModalTitle = document.getElementById("sermon-modal-title");
const sermonForm = document.getElementById("sermon-form");
const sermonTitleInput = document.getElementById("sermon-title");
const sermonScriptureInput = document.getElementById("sermon-scripture");
const sermonContentInput = document.getElementById("sermon-content");
const sermonList = document.getElementById("sermon-list");
const sermonEmpty = document.getElementById("sermon-empty");
const newSermonBtn = document.getElementById("new-sermon-btn");

let sermonItems = [];
let editingSermonId = null;

function startSermonListener() {
  const q = query(collection(db, "sermon_notes"), orderBy("createdAt", "desc"));
  onSnapshot(
    q,
    (snap) => {
      sermonItems = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      renderSermonList();
    },
    (err) => console.error("sermon listener error", err)
  );
}

function renderSermonList() {
  sermonEmpty.hidden = sermonItems.length > 0;
  sermonList.innerHTML = sermonItems
    .map(
      (item) => `
      <li class="item-card" data-id="${item.id}">
        <div class="item-meta"><span>${formatDate(item.createdAt)}</span></div>
        <div class="item-title">${escapeHtml(item.title)}</div>
        ${item.scripture ? `<div class="item-scripture">${escapeHtml(item.scripture)}</div>` : ""}
        <div class="item-text">${escapeHtml(item.content)}</div>
        <div class="item-actions">
          <button class="pill-btn" data-action="share-sermon" data-id="${item.id}">📤 Share</button>
          <button class="pill-btn" data-action="edit-sermon" data-id="${item.id}">Edit</button>
          <button class="pill-btn ghost" data-action="delete-sermon" data-id="${item.id}">Delete</button>
        </div>
      </li>
    `
    )
    .join("");
}

newSermonBtn.addEventListener("click", () => {
  editingSermonId = null;
  sermonModalTitle.textContent = "New Sermon Note";
  sermonForm.reset();
  sermonModal.hidden = false;
});

sermonForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const uid = getCurrentUid();
  if (!uid) return;
  const title = sermonTitleInput.value.trim();
  const scripture = sermonScriptureInput.value.trim();
  const content = sermonContentInput.value.trim();
  if (!title || !content) return;
  try {
    if (editingSermonId) {
      await updateDoc(doc(db, "sermon_notes", editingSermonId), { title, scripture, content });
    } else {
      await addDoc(collection(db, "sermon_notes"), {
        title,
        scripture,
        content,
        authorUid: uid,
        createdAt: serverTimestamp(),
      });
    }
    sermonModal.hidden = true;
  } catch (err) {
    console.error("save sermon note failed", err);
    alert("Could not save this note. Please try again.");
  }
});

sermonList.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = btn.dataset.id;
  const item = sermonItems.find((s) => s.id === id);
  if (!item) return;

  if (btn.dataset.action === "edit-sermon") {
    editingSermonId = id;
    sermonModalTitle.textContent = "Edit Sermon Note";
    sermonTitleInput.value = item.title || "";
    sermonScriptureInput.value = item.scripture || "";
    sermonContentInput.value = item.content || "";
    sermonModal.hidden = false;
  } else if (btn.dataset.action === "delete-sermon") {
    if (!confirm("Delete this sermon note?")) return;
    try {
      await deleteDoc(doc(db, "sermon_notes", id));
    } catch (err) {
      console.error("delete sermon failed", err);
    }
  } else if (btn.dataset.action === "share-sermon") {
    openExportModal({
      kind: "sermon",
      title: item.title,
      subtitle: item.scripture || "",
      body: item.content,
      footer: formatDate(item.createdAt),
    });
  }
});

// ---------- Lesson plans ----------
const lessonModal = document.getElementById("lesson-modal");
const lessonModalTitle = document.getElementById("lesson-modal-title");
const lessonForm = document.getElementById("lesson-form");
const lessonTitleInput = document.getElementById("lesson-title");
const lessonDateInput = document.getElementById("lesson-date");
const lessonContentInput = document.getElementById("lesson-content");
const lessonList = document.getElementById("lesson-list");
const lessonEmpty = document.getElementById("lesson-empty");
const newLessonBtn = document.getElementById("new-lesson-btn");

let lessonItems = [];
let editingLessonId = null;

function startLessonListener() {
  const q = query(collection(db, "lesson_plans"), orderBy("date", "desc"));
  onSnapshot(
    q,
    (snap) => {
      lessonItems = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
      renderLessonList();
    },
    (err) => console.error("lesson listener error", err)
  );
}

function renderLessonList() {
  lessonEmpty.hidden = lessonItems.length > 0;
  lessonList.innerHTML = lessonItems
    .map(
      (item) => `
      <li class="item-card" data-id="${item.id}">
        <div class="item-meta"><span>${escapeHtml(item.date)}</span></div>
        <div class="item-title">${escapeHtml(item.title)}</div>
        <div class="item-text">${escapeHtml(item.content)}</div>
        <div class="item-actions">
          <button class="pill-btn" data-action="edit-lesson" data-id="${item.id}">Edit</button>
          <button class="pill-btn ghost" data-action="delete-lesson" data-id="${item.id}">Delete</button>
        </div>
      </li>
    `
    )
    .join("");
}

newLessonBtn.addEventListener("click", () => {
  editingLessonId = null;
  lessonModalTitle.textContent = "New Lesson Plan";
  lessonForm.reset();
  lessonModal.hidden = false;
});

lessonForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const uid = getCurrentUid();
  if (!uid) return;
  const title = lessonTitleInput.value.trim();
  const date = lessonDateInput.value;
  const content = lessonContentInput.value.trim();
  if (!title || !date || !content) return;
  try {
    if (editingLessonId) {
      await updateDoc(doc(db, "lesson_plans", editingLessonId), { title, date, content });
    } else {
      await addDoc(collection(db, "lesson_plans"), {
        title,
        date,
        content,
        authorUid: uid,
        createdAt: serverTimestamp(),
      });
    }
    lessonModal.hidden = true;
  } catch (err) {
    console.error("save lesson plan failed", err);
    alert("Could not save this lesson plan. Please try again.");
  }
});

lessonList.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = btn.dataset.id;
  const item = lessonItems.find((l) => l.id === id);
  if (!item) return;

  if (btn.dataset.action === "edit-lesson") {
    editingLessonId = id;
    lessonModalTitle.textContent = "Edit Lesson Plan";
    lessonTitleInput.value = item.title || "";
    lessonDateInput.value = item.date || "";
    lessonContentInput.value = item.content || "";
    lessonModal.hidden = false;
  } else if (btn.dataset.action === "delete-lesson") {
    if (!confirm("Delete this lesson plan?")) return;
    try {
      await deleteDoc(doc(db, "lesson_plans", id));
    } catch (err) {
      console.error("delete lesson failed", err);
    }
  }
});
