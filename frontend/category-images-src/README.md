# Category images (base64 sources)

The 28 category images (27 categories + `generic-shopping-bag`) are committed
here as base64 **text** (`*.webp.b64`, wrapped at 76 chars) because the GitHub
snapshot push path only carries UTF-8 text, not binary files.

`frontend/scripts/decode-category-images.mjs` decodes them into
`frontend/public/category-images/*.webp`, which is generated and gitignored.
It runs automatically on `npm run dev`, `npm test`, and as the first step of
`npm run build` (the command Vercel runs), so the deployed site serves the
images at `/category-images/<name>.webp` as before. Run it manually with
`npm run decode-category-images` from `frontend/`.

To replace or add an image, encode the new WebP and commit the `.b64` file
(never commit the `.webp` itself):

```sh
base64 -w 76 new-image.webp > frontend/category-images-src/new-image.webp.b64
```

Then add/update the mapping in `frontend/shopping-ui.js` (`CATEGORY_IMAGES`)
and regenerate locally with `npm run decode-category-images`.
`frontend/tests/category-images.test.mjs` verifies every mapped image has a
valid `.b64` source whose decoded bytes match the generated `.webp`.
