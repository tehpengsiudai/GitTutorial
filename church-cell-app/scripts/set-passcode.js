// One-time/local admin script: hashes the group passcode and writes it to
// Firestore at secret/config. This is the ONLY place the passcode should
// ever be written — clients can never read or write that document (see
// firestore.rules), so this must be run locally with an admin credential.
//
// Usage:
//   npm install
//   node scripts/set-passcode.js [path/to/serviceAccountKey.json]
//
// If no path is given, it looks for serviceAccountKey.json in the project
// root. Download that key from:
//   Firebase Console -> Project Settings -> Service Accounts -> Generate new private key

const readline = require("readline");
const crypto = require("crypto");
const path = require("path");
const fs = require("fs");
const admin = require("firebase-admin");

const keyPath = process.argv[2] || path.join(__dirname, "..", "serviceAccountKey.json");

if (!fs.existsSync(keyPath)) {
  console.error(`Service account key not found at: ${keyPath}`);
  console.error(
    "Download one from Firebase Console -> Project Settings -> Service Accounts -> " +
      "Generate new private key, then either save it as serviceAccountKey.json in the " +
      "project root or pass its path as an argument to this script."
  );
  process.exit(1);
}

admin.initializeApp({
  credential: admin.credential.cert(JSON.parse(fs.readFileSync(keyPath, "utf8"))),
});

const db = admin.firestore();

function ask(question) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  return new Promise((resolve) => rl.question(question, (answer) => {
    rl.close();
    resolve(answer);
  }));
}

async function main() {
  const raw = await ask("Enter the new group passcode: ");
  const passcode = raw.trim();
  if (!passcode) {
    console.error("Passcode cannot be empty.");
    process.exit(1);
  }

  const passcodeHash = crypto.createHash("sha256").update(passcode).digest("hex");
  await db.doc("secret/config").set({ passcodeHash });

  console.log("Passcode set. Cell group members can now unlock the app with this passcode.");
  process.exit(0);
}

main().catch((err) => {
  console.error("Failed to set passcode:", err);
  process.exit(1);
});
