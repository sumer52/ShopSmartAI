import {readFile,writeFile} from 'node:fs/promises';
import {favicons} from 'favicons';
const logo=new URL('../public/shopsmart.svg',import.meta.url);
const optimized=await readFile(logo,'utf8');
const result=await favicons(Buffer.from(optimized),{appName:'ShopSmart AI',theme_color:'#0b0a08',background:'#0b0a08',icons:{android:false,appleIcon:true,appleStartup:false,favicons:true,windows:false,yandex:false}});
for(const image of result.images)if(['apple-touch-icon.png','favicon.ico','favicon-32x32.png'].includes(image.name))await writeFile(new URL('../public/'+image.name,import.meta.url),image.contents);
console.log('Browser and touch icons generated');
