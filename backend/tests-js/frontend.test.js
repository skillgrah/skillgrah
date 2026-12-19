const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
let JSDOM, VirtualConsole;
try { ({ JSDOM, VirtualConsole } = require('jsdom')); } catch { JSDOM = null; }
const root = path.resolve(__dirname, '..');
const categories = ['technology','creative','life-skills','communication','business','science','finance'].map((slug,i)=>({slug,name:['Technology & Computers','Creative & Design','Practical Life Skills','Communication & Languages','Entrepreneurship & Business','Science & Experiments','Financial Literacy'][i],blurb:'Learn useful skills.'}));
const skills = [
 {id:'intro-python',cat:'technology',title:'Introduction to Python',level:'Beginner',format:['Home','Online'],summary:'Learn Python programming.',outcomes:['Write programs'],prereq:'None',duration_hours_min:null,duration_hours_max:null},
 {id:'advanced-python',cat:'technology',title:'Advanced Python',level:'Advanced',format:['Online'],summary:'Build Python applications.',outcomes:['Build apps'],prereq:'Python basics',duration_hours_min:10,duration_hours_max:18},
 {id:'intro-design',cat:'creative',title:'Introduction to Design',level:'Beginner',format:['Home'],summary:'Learn visual design basics.',outcomes:['Create layouts'],prereq:'None',duration_hours_min:4,duration_hours_max:6}
];
function response(data){return Promise.resolve({ok:true,json:()=>Promise.resolve(data)});}
async function openPage(file, query = '') {
 const errors = new VirtualConsole();
 const html = fs.readFileSync(path.join(root, file), 'utf8');
 const dom = new JSDOM(html, {url:`https://skillgrah.test/${file}${query}`,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:errors,beforeParse(window){window.fetch=(url)=>String(url).includes('/api/categories')?response(categories):response(skills);}});
 dom.window.eval(fs.readFileSync(path.join(root,'assets/config.js'),'utf8'));
 dom.window.eval(fs.readFileSync(path.join(root,'assets/app.js'),'utf8'));
 await new Promise(resolve=>setTimeout(resolve,30));
 return dom;
}
test('mobile navigation opens, updates aria-expanded, and closes with Escape', {skip:!JSDOM && 'Install jsdom devDependency'}, async()=>{
 const dom=await openPage('index.html');const {document,KeyboardEvent,MouseEvent}=dom.window;
 const button=document.querySelector('.menu'), list=document.querySelector('#main-nav');
 assert.ok(button);assert.equal(button.getAttribute('aria-expanded'),'false');
 button.dispatchEvent(new MouseEvent('click',{bubbles:true}));
 assert.equal(button.getAttribute('aria-expanded'),'true');assert.ok(list.classList.contains('open'));
 list.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
 assert.equal(button.getAttribute('aria-expanded'),'false');assert.ok(!list.classList.contains('open'));
 dom.window.close();
});
test('combined filters retain URL state and unspecified duration remains visible without duration filter', {skip:!JSDOM && 'Install jsdom devDependency'}, async()=>{
 const dom=await openPage('explore.html','?category=technology');const {document,Event}=dom.window;
 const form=document.querySelector('#filters');
 assert.ok(document.querySelector('#results article'));
 form.elements.q.value='python';form.elements.level.value='Beginner';form.elements.format.value='Home';
 form.dispatchEvent(new Event('input',{bubbles:true}));
 assert.equal(document.querySelectorAll('#results article').length,1);
 assert.ok(dom.window.location.search.includes('q=python'));
 assert.ok(dom.window.location.search.includes('level=Beginner'));
 assert.ok(dom.window.location.search.includes('format=Home'));
 assert.match(document.querySelector('#results').textContent,/Introduction to Python/);
 form.elements.duration.value='5-20';form.dispatchEvent(new Event('input',{bubbles:true}));
 assert.equal(document.querySelectorAll('#results article').length,0);
 dom.window.close();
});
test('live client metadata updates existing tags and does not duplicate them', {skip:!JSDOM && 'Install jsdom devDependency'}, async()=>{
 const dom=await openPage('category.html','?c=technology');const {document}=dom.window;
 assert.equal(document.querySelectorAll('meta[name="description"]').length,1);
 assert.equal(document.querySelectorAll('meta[property="og:title"]').length,1);
 assert.equal(document.querySelectorAll('link[rel="canonical"]').length,1);
 dom.window.close();
});

test('header and footer render one wordmark each without duplicate brand text', {skip:!JSDOM && 'Install jsdom devDependency'}, async()=>{
 const dom=await openPage('index.html');const {document}=dom.window;
 const logos=[...document.querySelectorAll('#site-header a.logo, #site-footer a.logo')];
 assert.equal(logos.length,2);
 for(const logo of logos){
  assert.equal(logo.textContent.trim(),'');
  assert.equal(logo.querySelectorAll(':scope > img').length,1);
  assert.equal(logo.querySelector('img').alt,'Skillgrah — Skills at Your Home');
 }
 assert.doesNotMatch(document.querySelector('#site-footer .logo + p').textContent,/Skills at Your Home/);
 dom.window.close();
});
test('removing the category filter chip clears the cat field and URL state', {skip:!JSDOM && 'Install jsdom devDependency'}, async()=>{
 const dom=await openPage('explore.html','?category=technology');const {document,location,MouseEvent}=dom.window;
 assert.equal(document.querySelectorAll('#results article').length,2);
 const categoryChip=[...document.querySelectorAll('.filter-chip')].find(x=>x.textContent.includes('Category: Technology & Computers'));
 assert.ok(categoryChip);
 categoryChip.querySelector('button').dispatchEvent(new MouseEvent('click',{bubbles:true}));
 assert.equal(document.querySelector('#filters').elements.cat.value,'');
 assert.equal(document.querySelectorAll('#results article').length,3);
 assert.equal(new URLSearchParams(location.search).has('category'),false);
 dom.window.close();
});
