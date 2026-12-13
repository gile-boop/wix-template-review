const fs = require('node:fs/promises');
const sharp = require('sharp');
const path = require('node:path');

async function run() {
  const dir=process.argv[2], jobs=JSON.parse(await fs.readFile(path.join(dir,'svg-jobs.json'),'utf8'));
  const result={};
  for (const [key,filename] of Object.entries(jobs)) {
    try {
      const source=path.join(dir,filename);
      const {data,info}=await sharp(source,{density:144,limitInputPixels:32000000}).resize({width:800,height:800,fit:'inside'})
        .ensureAlpha().raw().toBuffer({resolveWithObject:true});
      let left=info.width,top=info.height,right=-1,bottom=-1;
      for(let y=0;y<info.height;y++) for(let x=0;x<info.width;x++) {
        if(data[(y*info.width+x)*4+3]===0) continue;
        left=Math.min(x,left);right=Math.max(x,right);top=Math.min(y,top);bottom=Math.max(y,bottom);
      }
      await sharp(data,{raw:info}).png()
        .toFile(path.join(dir,'previews',key+'.png'));
      if(right>=left) result[key]=[left/info.width,top/info.height,(right-left+1)/info.width,(bottom-top+1)/info.height];
    } catch(e){console.error(key,e.message)}
  }
  await fs.writeFile(path.join(dir,'svg-bounds.json'),JSON.stringify(result));
}
run().catch(e=>{console.error(e);process.exitCode=1});
