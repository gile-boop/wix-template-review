/* Collect publicly rendered template media with Playwright. */
const { chromium, devices } = require('playwright');
const fs = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');

const [viewer, output, pageLimit = '60'] = process.argv.slice(2);
if (!viewer || !output || !Number.isInteger(+pageLimit) || +pageLimit < 1)
  throw Error('Usage: node collect.cjs VIEWER_URL RUN_DIRECTORY [MAX_PAGES]');
const id = value => createHash('sha256').update(value).digest('hex').slice(0, 18);
const modes = ['Desktop', 'Mobile'];

// Executed in the page. Capture identifiers and page context while they are still together.
function inspectPage() {
  const items = [];
  let embedded = 0;
  const locationFor = el => {
    const section = el.closest('section, header, footer, article, [role="region"]');
    const label = section?.querySelector('h1,h2,h3')?.textContent.trim().slice(0, 100);
    return { section: label || section?.getAttribute('aria-label') || section?.tagName.toLowerCase() || '',
      component: el.closest('[id^="comp-"]')?.id || '', alt: el.getAttribute('alt') || '' };
  };
  function add(url, el, other = {}) {
    if (!url) return;
    if (/^(data|blob):/i.test(url)) { embedded++; return }
    items.push({url, ...locationFor(el), ...other});
  }
  for (const el of document.querySelectorAll('[data-image-info]')) {
    try {
      const data = JSON.parse(el.dataset.imageInfo).imageData;
      if (!data?.uri) continue;
      let url = data.uri;
      if (!url.includes('/') && !url.startsWith('data:')) url = 'https://static.wixstatic.com/media/' + url;
      add(url, el, {name:data.name, declared:[data.width, data.height], kind:'component media'});
    } catch {}
  }
  for (const el of document.querySelectorAll('img, picture source, image, video[poster]')) {
    for (const url of [el.currentSrc, el.src, el.getAttribute('data-src'), el.getAttribute('href'),
        el.getAttribute('xlink:href'), el.poster]) if (typeof url === 'string') add(url, el);
    for (const entry of (el.getAttribute('srcset') || '').split(/,\s+(?=https?:|\/)/))
      if (entry) add(entry.trim().split(/\s/)[0], el);
  }
  for (const el of document.querySelectorAll('body *')) {
    if (!(el instanceof HTMLElement)) continue;
    const style = getComputedStyle(el);
    for (const paint of [style.backgroundImage,style.maskImage])
      for (const m of paint.matchAll(/url\(["']?([^"')]+)["']?\)/g)) add(m[1], el, {kind:'CSS image'});
  }
  for (const el of document.querySelectorAll('svg')) {
    if (el.parentElement?.closest('svg') || !el.querySelector('path,rect,ellipse,polygon,circle,line,use,image,polyline,text')) continue;
    const componentAsset = el.hasAttribute('data-type') || !!el.closest('.wixui-vector-image,[data-testid="marquee-item-separator"]');
    const s = el.cloneNode(true);
    const shapeId = s.getAttribute('wixshapeid');
    s.removeAttribute('wixshapeid');
    s.setAttribute('xmlns','http://www.w3.org/2000/svg');
    items.push({...locationFor(el), inline:new XMLSerializer().serializeToString(s),
      shapeId, kind:componentAsset ? 'inline artwork' : 'interface graphic', svgType:el.getAttribute('data-type') || ''});
  }
  return {items, embedded, links:[...document.querySelectorAll('a[href]')].map(a=>a.href),
    frames:[...document.querySelectorAll('iframe[src]')].map(f=>f.src).filter(u=>u.startsWith('http')),
    title:document.title};
}

async function main() {
  await fs.mkdir(path.join(output,'inline'), {recursive:true});
  const browser = await chromium.launch(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {});
  try {
    const contexts = [await browser.newContext({viewport:{width:1440,height:900}}),
      await browser.newContext({...devices['Pixel 7']})];
    const landing = await contexts[0].newPage();
    const response = await landing.goto(viewer,{waitUntil:'domcontentloaded',timeout:45000});
    if (!response?.ok()) throw Error('Viewer returned HTTP ' + response?.status());
    const frame = landing.locator('iframe[data-hook="desktop-iframe"]');
    const wrapped = new URL(landing.url()).pathname.includes('/website-template/view/');
    if (wrapped) await frame.first().waitFor({state:'attached',timeout:15000});
    const root = new URL(await frame.count() ? await frame.first().getAttribute('src') : landing.url(), landing.url());
    root.hash = ''; root.search = ''; root.pathname = root.pathname.replace(/\/$/,'') || '/';
    await landing.close();
    const queue = [root.href], seen = new Set(queue), assets = new Map(), pages = [];
    function addPage(href) {
      let u; try {u=new URL(href)} catch {return}
      if (u.origin !== root.origin || (root.pathname !== '/' && u.pathname !== root.pathname && !u.pathname.startsWith(root.pathname+'/'))) return;
      if (/\.(pdf|jpe?g|svg|webp|png|zip)$/i.test(u.pathname)) return;
      u.hash = ''; u.pathname=u.pathname.replace(/\/$/,'') || '/';
      for (const k of [...u.searchParams.keys()]) if (/^utm_|^experimentsoff$/i.test(k)) u.searchParams.delete(k);
      if (!seen.has(u.href)) {seen.add(u.href);queue.push(u.href)}
    }
    async function record(item, url, mode) {
      let key, source, proof, inlinePath;
      if (item.inline) {
        key=id(item.inline); source=''; proof='rendered inline';
        inlinePath='inline/'+key+'.svg';
        if (!assets.has(key)) await fs.writeFile(path.join(output,inlinePath),item.inline);
      } else {
        if (!item.url || /^(data|blob):/i.test(item.url)) return;
        let u; try {u=new URL(item.url,url)} catch {return}
        if (!['https:','http:'].includes(u.protocol)) return;
        u.hash='';
        const wix=/^(static|images)\.wixstatic\.com$/i.test(u.hostname) && /^\/(media|shapes)\/[^/]+/.test(u.pathname);
        if (wix) {
          const match = u.pathname.match(/^(\/(?:media|shapes)\/[^/]+)(?:\/v1\/.*)?$/);
          if (match) {u.pathname=match[1];u.search='';proof='Wix media source'}
        }
        source=u.href; key=id(source); proof ||= 'displayed file';
      }
      let asset=assets.get(key);
      if (!asset) {asset={key,source,proof,inlinePath,types:[],names:[],declared:[],placements:[]};assets.set(key,asset)}
      for(const [field,value] of [['types',item.kind],['names',item.name],['declared',item.declared?.every(Number.isFinite) ? item.declared.join(' × ') : null]])
        if(value && !asset[field].includes(value)) asset[field].push(value);
      if (item.svgType) asset.svgType=item.svgType;
      if (item.shapeId && /^[a-zA-Z0-9_~-]+\.svg$/i.test(item.shapeId)) {
        asset.shapeSource='https://static.wixstatic.com/shapes/'+item.shapeId;
      }
      const at={url,mode,section:item.section||'',component:item.component||'',alt:item.alt||''};
      if (!asset.placements.some(p=>Object.keys(at).every(k=>p[k]===at[k]))) asset.placements.push(at);
    }
    async function scan(url, i) {
      const page=await contexts[i].newPage(), network=new Set();
      const result={url,mode:modes[i]};
      page.on('response',r=>{
        if (r.request().resourceType()==='image' && /^https?:\/\/(static|images)\.wixstatic\.com\/(media|shapes)\//.test(r.url())) network.add(r.url());
      });
      try {
        const res=await page.goto(url,{waitUntil:'domcontentloaded',timeout:45000});
        if (!res?.ok()) throw Error('HTTP '+res?.status());
        const effective = new URL(page.url());
        if (effective.origin!==root.origin || (root.pathname!=='/' && effective.pathname!==root.pathname && !effective.pathname.startsWith(root.pathname+'/'))) throw Error('Redirect outside template');
        await page.waitForTimeout(650);
        for(let j=0;j<35;j++) {
          const bottom=await page.evaluate(()=>{window.scrollBy(0,innerHeight*.85);return scrollY+innerHeight>=document.documentElement.scrollHeight-2});
          if (bottom) break;
          if(j===34) result.scrollLimit=true;
          await page.waitForTimeout(90);
        }
        await page.waitForTimeout(450);
        const data=await page.evaluate(inspectPage);
        result.title=data.title; result.embedded=data.embedded; result.frames=[...new Set(data.frames)];
        for (const it of data.items) await record(it,url,modes[i]);
        for (const media of network) await record({url:media,kind:'network image'},url,modes[i]);
        data.links.forEach(addPage);
      } catch(e) {result.error=e.message.split('\n')[0]}
      finally {await page.close()}
      pages.push(result);
    }
    for(let start=0;start<queue.length && start<+pageLimit;) {
      const urls=queue.slice(start,Math.min(start+2,+pageLimit));
      await Promise.all(urls.flatMap(url=>modes.map((_,i)=>scan(url,i))));
      start+=urls.length;
      console.log('Scanned',start,'of',queue.length,'pages');
    }
    for (const a of [...assets.values()]) {
      if (!a.shapeSource) continue;
      const key=id(a.shapeSource);
      const linked=assets.get(key);
      if (linked) {
        linked.placements.push(...a.placements);
        linked.types=[...new Set([...linked.types,...a.types])];
        linked.svgType ||= a.svgType;
        linked.inlinePath ||= a.inlinePath;
      } else {
        assets.set(key,{...a,key,source:a.shapeSource,proof:'Wix media source'});
      }
      assets.delete(a.key);
    }
    await fs.writeFile(path.join(output,'inventory.json'),JSON.stringify({viewer,root:root.href,
      collected:new Date().toISOString(),pages,pending:queue.slice(+pageLimit),assets:[...assets.values()]},null,2));
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
