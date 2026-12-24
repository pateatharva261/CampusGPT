# CampusGPT frontend

Follow the [root setup guide](../README.md) for FastAPI and MongoDB. Copy
[.env.example](.env.example) to `.env.local` for local development and set
`CAMPUS_API` to the FastAPI origin. Leave `VITE_API_URL` blank to use the Vite proxy.
Run `npm ci` followed by `npm run dev`.

On Vercel set `VITE_API_URL` to the Render HTTPS origin and redeploy. Allow the
Vercel origin in the backend's `CORS_ORIGINS`. Keep credentials out of Vite.

Use `npm run format:check` and `npm run build` before publishing. The browser tests
run from the backend folder with `python -m tests.browser` after the build.
The browser stores the JWT in session storage for the current tab.

## Sign-in artwork

The built-in imagegen tool generated `frontend/public/campus.png` using this prompt.

> Create an original 3:2 landscape illustration of a grand university campus for the bottom half of a minimalist sign-in page. Pure black ink on pure white, refined vintage copperplate engraving. A central domed library with a lantern, neoclassical columns and wide steps, long academic wings, mature trees framing both edges and tiny students walking along a path. A few distant birds. Fine crosshatching with clear deep shadows. Full bleed left, right and bottom. Keep the top sky white and empty. No signage, lettering, color or border.