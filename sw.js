const CACHE='giba-financeiro-public-v13.10';
const CORE=['./','./index.html','./manifest.webmanifest','./icons/icon-192.png','./icons/icon-512.png','./icons/icon-maskable-512.png'];
const base=new URL(self.registration.scope);
const coreUrls=new Set(CORE.map(path=>new URL(path,base).href));
const appUrls=new Set(['./','./index.html'].map(path=>new URL(path,base).href));
const home=new URL('./index.html',base).href;
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(CORE)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(Promise.all([caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE&&k.startsWith('giba-financeiro-public-')).map(k=>caches.delete(k)))),self.clients.claim()])));
self.addEventListener('fetch',event=>{
 const req=event.request;
 if(req.method!=='GET')return;
 const url=new URL(req.url);
 if(url.origin!==base.origin)return;
 const canonical=new URL(url.href);canonical.search='';canonical.hash='';
 if(req.mode==='navigate'){
  if(!appUrls.has(canonical.href))return;
  event.respondWith(fetch(req).then(async r=>{
   if(r.ok&&r.headers.get('content-type')?.includes('text/html')&&appUrls.has(new URL(r.url||canonical.href).origin+new URL(r.url||canonical.href).pathname)){
    try{await (await caches.open(CACHE)).put(home,r.clone())}catch(_){}
   }
   return r;
  }).catch(async()=>await (await caches.open(CACHE)).match(home)||Response.error()));
 }else{
  if(!coreUrls.has(canonical.href))return;
  event.respondWith((async()=>{
   const cache=await caches.open(CACHE);
   const hit=await cache.match(canonical.href);if(hit)return hit;
   try{const r=await fetch(req);if(r.ok&&!r.redirected){try{await cache.put(canonical.href,r.clone())}catch(_){}}return r}catch(_){return Response.error()}
  })());
 }
});
