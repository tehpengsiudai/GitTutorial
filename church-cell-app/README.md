# Forever Praise Cell Group App

A private, mobile-first app for the cell group: prayer requests, sermon notes, and lesson
plans, shared live via Firestore and gated behind one group passcode. The passcode gate is
enforced by `firestore.rules` at the database level, not just hidden in the UI — see the
comments at the top of that file for how it works.

## One-time setup

### 1. Enable Anonymous Authentication

The app signs everyone in anonymously (invisibly, no login screen) so Firestore rules have
something to key the passcode-gate check off of.

1. Open the [Firebase Console](https://console.firebase.google.com/project/foreverpraiseyccl/authentication/providers)
   for this project.
2. Authentication → Sign-in method → enable **Anonymous**.

### 2. Set the group passcode

The passcode is never stored in plaintext and is never written by a client — you set it
once via a local admin script.

1. Download a service account key: Firebase Console → Project Settings → Service accounts →
   **Generate new private key**. Save the downloaded file as `serviceAccountKey.json` in
   this folder (it's already git-ignored — never commit it).
2. Install dependencies and run the script:
   ```
   npm install
   npm run set-passcode
   ```
3. Type the passcode when prompted. This hashes it (SHA-256) and writes only the hash to
   `secret/config` in Firestore.

Re-run this script any time you want to change the group passcode.

### 3. Deploy the security rules

```
npm install -g firebase-tools   # if you don't already have the CLI
firebase login
firebase deploy --only firestore:rules
```

Review `firestore.rules` before deploying — this is what actually enforces the gate.

### 4. Run / host the app

The app itself is plain static HTML/CSS/JS with no build step.

- **Locally:** `npx serve .` (or any static file server) from this folder, then open the
  printed URL.
- **Firebase Hosting:** `firebase deploy --only hosting` (config already in `firebase.json`).

## How the passcode gate works (short version)

1. Every visitor is silently signed in with Firebase Anonymous Auth, giving them a stable
   `uid`.
2. Entering the passcode hashes it client-side and attempts to create a `sessions/{uid}`
   document. The Firestore rule for that path only allows the write if the hash matches
   the one stored in `secret/config` — a document clients can never read directly, but
   which rules can check internally. Wrong passcode → the write is rejected.
3. Every other collection's rules require that `sessions/{uid}` document to exist for the
   requesting `uid`. So even someone who copies the public Firebase config out of the page
   source and calls the Firestore API directly still can't read or write group data without
   first passing the passcode check.
4. The "Lock" button in the header signs out, which drops the local anonymous session; the
   next visit gets a fresh `uid` with no session doc, so the passcode is required again.

## Data model

| Collection         | Notes                                                                 |
| ------------------ | ---------------------------------------------------------------------|
| `secret/config`     | `{ passcodeHash }` — no client read/write rule at all.               |
| `sessions/{uid}`    | `{ passcodeHash, verifiedAt }` — the "unlock" record for one device.  |
| `prayer_requests`   | Name optional (anonymous if blank), `prayingUids` array, `answered`. |
| `sermon_notes`      | `title`, `scripture`, `content`.                                      |
| `lesson_plans`      | `title`, `date`, `content`.                                          |

## Sharing as an image

Sermon notes and answered prayers have a "Share" button that renders a static PNG card
(Canvas 2D, no external library) from the note's text and offers Download / native Share
Sheet. The image contains no link, ID, or reference back into the app — it's a plain
picture, safe to post to Instagram/WhatsApp without exposing any live data.
