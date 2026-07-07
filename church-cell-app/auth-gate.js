import { auth, db } from "./firebase-init.js";
import {
  signInAnonymously,
  onAuthStateChanged,
  signOut,
} from "https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js";
import {
  doc,
  getDoc,
  setDoc,
  serverTimestamp,
} from "https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js";

let currentUid = null;

const gateScreen = document.getElementById("gate-screen");
const appRoot = document.getElementById("app");
const gateForm = document.getElementById("gate-form");
const gatePasscodeInput = document.getElementById("gate-passcode");
const gateError = document.getElementById("gate-error");
const gateLoading = document.getElementById("gate-loading");
const lockBtn = document.getElementById("lock-btn");

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function showApp() {
  gateScreen.hidden = true;
  appRoot.hidden = false;
  window.dispatchEvent(new CustomEvent("app:unlocked", { detail: { uid: currentUid } }));
}

function showGate() {
  appRoot.hidden = true;
  gateScreen.hidden = false;
  gatePasscodeInput.value = "";
  gateError.hidden = true;
}

async function checkExistingSession(uid) {
  gateLoading.hidden = false;
  try {
    const snap = await getDoc(doc(db, "sessions", uid));
    if (snap.exists()) {
      showApp();
    } else {
      showGate();
    }
  } catch (err) {
    console.error("Session check failed", err);
    showGate();
  } finally {
    gateLoading.hidden = true;
  }
}

onAuthStateChanged(auth, async (user) => {
  if (!user) {
    try {
      await signInAnonymously(auth);
    } catch (err) {
      console.error("Anonymous sign-in failed", err);
    }
    return;
  }
  currentUid = user.uid;
  await checkExistingSession(user.uid);
});

gateForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  gateError.hidden = true;
  const passcode = gatePasscodeInput.value.trim();
  if (!passcode || !currentUid) return;

  gateLoading.hidden = false;
  try {
    const passcodeHash = await sha256Hex(passcode);
    await setDoc(doc(db, "sessions", currentUid), {
      passcodeHash,
      verifiedAt: serverTimestamp(),
    });
    showApp();
  } catch (err) {
    // Rules reject the write (permission-denied) when the hash doesn't match.
    console.error("Unlock failed", err);
    gateError.hidden = false;
  } finally {
    gateLoading.hidden = true;
  }
});

lockBtn.addEventListener("click", async () => {
  await signOut(auth);
  currentUid = null;
  showGate();
});

export function getCurrentUid() {
  return currentUid;
}
