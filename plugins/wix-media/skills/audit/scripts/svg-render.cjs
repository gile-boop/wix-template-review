// Render SVG files to PNG for the review desk: node svg-render.cjs <size> <in.svg> <out.png> [<in.svg> <out.png> ...]
const sharp = require('sharp');

async function run() {
  const [size, ...pairs] = process.argv.slice(2);
  for (let i = 0; i < pairs.length; i += 2) {
    await sharp(pairs[i], { density: 72 * Number(size) / 200 }).resize({ width: Number(size), height: Number(size), fit: 'inside' })
      .png().toFile(pairs[i + 1]);
  }
}
run().catch(e => { console.error(e.message); process.exitCode = 1; });
