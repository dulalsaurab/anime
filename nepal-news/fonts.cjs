const {GlobalFonts} = require('@napi-rs/canvas');
const path = require('node:path');
for (const weight of ['Regular','Bold']) {
  GlobalFonts.registerFromPath(path.join(__dirname,'assets','NotoSansDevanagari-'+weight+'.ttf'),'Noto Sans Devanagari');
}
if (!GlobalFonts.has('Noto Sans Devanagari')) throw Error('Bundled font failed to load');
