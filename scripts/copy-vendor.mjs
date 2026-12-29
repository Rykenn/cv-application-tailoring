import fs from "node:fs";
import path from "node:path";

const vendorDir = path.resolve("static/vendor");
fs.mkdirSync(vendorDir, { recursive: true });

const files = [
  ["node_modules/htmx.org/dist/htmx.min.js", "htmx.min.js"],
  ["node_modules/alpinejs/dist/cdn.min.js", "alpine.min.js"],
  ["node_modules/basecoat-css/dist/js/all.min.js", "basecoat.all.min.js"],
];

for (const [src, destName] of files) {
  const srcPath = path.resolve(src);
  const destPath = path.join(vendorDir, destName);
  if (!fs.existsSync(srcPath)) {
    throw new Error(`Missing vendor asset: ${srcPath}`);
  }
  fs.copyFileSync(srcPath, destPath);
  console.log(`Copied ${src} -> static/vendor/${destName}`);
}
