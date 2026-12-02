# Streak Keeper

A personal habit tracker: create habits, check them off daily, see streaks, per-habit streak goals, a dashboard and a month calendar.
It's a single static page (`index.html`), so any static host works. It's set up for GitHub Pages.

## Hosting on GitHub Pages

1. In this repo, open **Settings → Pages**.
2. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
3. Pick the **main** branch and the **/ (root)** folder, then **Save**.
4. After a minute the tracker is live at `https://<your-username>.github.io/<repo-name>/`.

On a phone, open that link and use **Add to Home Screen** to get an app icon.

## Where your data is saved

- **By default: in this browser on this device.** No account is needed. Clearing browser data erases it, and it doesn't sync between devices.
- **Optional: cloud sync with your own free Firebase project.** You sign in with Google and your habits sync across devices.
  Choose **Set up cloud sync** at the bottom of the dashboard and follow the steps there.

Either way, use **Download backup** now and then. A backup file can be restored on any copy of the tracker,
including the claude.ai version (the backup format is the same).

## Cloud sync: Firestore security rules

Paste these on the **Firestore Database → Rules** tab and choose **Publish**. They let each signed-in person read and write only their own habits:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /users/{userId}/{document=**} {
      allow read, write: if request.auth != null && request.auth.uid == userId;
    }
  }
}
```

Also add your Pages domain (for example `alikzi.github.io`) under **Authentication → Settings → Authorized domains**.
