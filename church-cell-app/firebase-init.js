import { initializeApp } from "https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js";
import { getAuth } from "https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js";
import { getFirestore } from "https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js";

// Firebase web config is not a secret by design — access to data is
// controlled entirely by firestore.rules (see the passcode gate in
// auth-gate.js), not by hiding this object.
const firebaseConfig = {
  apiKey: "AIzaSyDKR5NfwcUzWY59HKThLjxkruyMc_YyfpE",
  authDomain: "foreverpraiseyccl.firebaseapp.com",
  projectId: "foreverpraiseyccl",
  storageBucket: "foreverpraiseyccl.firebasestorage.app",
  messagingSenderId: "295968724488",
  appId: "1:295968724488:web:3e6906ca04a5bf229fa3bd",
};

export const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
export const db = getFirestore(app);
