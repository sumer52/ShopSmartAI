import {readFile,writeFile} from 'node:fs/promises';
import {optimize} from 'svgo';
import {favicons} from 'favicons';
const logo=new URL('../public/shopsmart.svg',import.meta.url);
const optimized=optimize(await readFile(logo,'utf8'),{multipass:true}).data;
await writeFile(logo,optimized+'\n');
const result=await favicons(Buffer.from(optimized),{appName:'ShopSmart AI',theme_color:'#101214',background:'#101214',icons:{android:false,appleIcon:true,appleStartup:false,favicons:true,windows:false,yandex:false}});
for(const image of result.images)if(['apple-touch-icon.png','favicon.ico','favicon-32x32.png'].includes(image.name))await writeFile(new URL('../public/'+image.name,import.meta.url),image.contents);
console.log('Logo optimized; browser and touch icons generated');
