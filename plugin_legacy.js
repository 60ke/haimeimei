import CryptoJS from 'CRYPTO_MODULE';
import {posix as path} from 'node:path';
import fs from 'node:fs';
const request=JSON.parse(argumentsJSON);
const Body=Object.fromEntries(['json','text','bytes','form'].map(type=>[type,payload=>({type,payload})]));
const ResponseType={JSON:1,Text:2,Binary:3};
async function tauriFetch(url,options={}){
  const target=new URL(url);
  for(const [k,v] of Object.entries(options.query||{}))target.searchParams.set(k,v);
  const headers=new Headers(options.headers||options.header);
  let body=options.body;
  if(body?.type){
    const type=body.type.toLowerCase(),value=body.payload;
    if(type==='json'){body=JSON.stringify(value);if(!headers.has('Content-Type'))headers.set('Content-Type','application/json')}
    else if(type==='text')body=String(value);
    else if(type==='bytes')body=Uint8Array.from(value);
    else if(type==='form'){
      body=headers.get('Content-Type')?.includes('application/x-www-form-urlencoded')?new URLSearchParams():new FormData();
      for(const [k,v] of Object.entries(value))body.append(k,v);
    }
  }
  const response=await fetch(target.href,{method:options.method||'GET',headers,body});
  const data=options.responseType===3?Array.from(new Uint8Array(await response.arrayBuffer())):
    options.responseType===2?await response.text():await response.json();
  return {ok:response.ok,status:response.status,url:response.url,headers:Object.fromEntries(response.headers),data}
}
const Database={load:async location=>{
  const db=await manggo.sqlite.open(String(location).replace(/^sqlite:/,''),{mode:'readWrite'});
  return {select:db.query,execute:db.execute,close:db.close};
}};
async function pot(entry,args){
  const options=args.pop(),kind=request.legacyInfo.plugin_type;
  const fn=entry.__legacyEntries[kind]||entry[kind]||entry.default?.[kind]||entry.default;
  const setResult=text=>options.setResult({kind:'translation',text:String(text),format:'plain'});
  const utils={...options.utils,Database,CryptoJS,tauriFetch,http:{fetch:tauriFetch,Body,ResponseType},setResult};
  if(kind==='recognize'){
    const orig=utils.readBinaryFile;
    utils.readBinaryFile=async name=>String(name)==='/data/pot_screenshot_cut.png'?Uint8Array.from(Buffer.from(args[0],'base64')):Uint8Array.from(await orig(name));
  }
  Object.assign(globalThis,{CryptoJS,Body,ResponseType});
  if(kind==='collection'){const a=args[0];args=[a.sourceText,a.translationResult]}
  const value=await fn(...args,{...options,utils,setResult});
  if(kind==='translate' && typeof value==='string')return {kind:'translation',text:value};
  if(kind==='translate' && Array.isArray(value?.explanations)){
    const meanings=value.explanations.map(e=>({partOfSpeech:e.trait,translations:e.explains}));
    const pronunciations=(value.pronunciations||[]).map(p=>({label:p.region,phonetic:p.symbol,
      ...(p.voice?{audio:{base64:Buffer.from(p.voice).toString('base64')}}:{})}));
    return {kind:'dictionary',dictionary:{word:args[0],pronunciations,meanings}};
  }
  return value;
}
class Data {
  constructor(value){this.raw=Buffer.from(value||[])}
  get byteArray(){return Array.from(this.raw)}
  get length(){return this.raw.length}
  get toUTF8(){try{return new TextDecoder('utf-8',{fatal:true}).decode(this.raw)}catch{return undefined}}
  get toBase64(){return this.raw.toString('base64')}
  get toHex(){return this.raw.toString('hex')}
  subdataInRange(loc,len){return new Data(this.raw.subarray(loc,loc+len))}
  byteAtIndex(index){return this.raw[index]}
  appendData(value){this.raw=Buffer.concat([this.raw,value.raw])}
}
const dataAPI={fromUTF8:s=>new Data(Buffer.from(s,'utf8')),fromBase64:s=>new Data(Buffer.from(s,'base64')),
  fromHex:s=>new Data(Buffer.from(s,'hex')),fromByteArray:a=>new Data(a)};
function fileName(s){return String(s).replace(/^\$sandbox(?=\/|$)/,'/data').replace(/^\$this(?=\/|$)/,'/package')}
function bobHTTP(){
  const send=async options=>{
    if(typeof options==='string')options={url:options};
    const headers=new Headers(options.header||options.headers),url=new URL(options.url);
    for(const [key,value] of Object.entries(options.query||{}))url.searchParams.set(key,value);
    let body=options.body;
    if(body instanceof Data)body=body.raw;
    else if(body && typeof body==='object'){
      if(headers.get('content-type')?.includes('urlencoded'))body=new URLSearchParams(body);
      else{body=JSON.stringify(body);if(!headers.has('content-type'))headers.set('content-type','application/json')}
    }
    try{
      const r=await fetch(url.href,{method:options.method||'GET',headers,body});
      const parts=[];const reader=r.body?.getReader();const decoding=new TextDecoder();
      if(reader)for(;;){const {done,value}=await reader.read();if(done)break;parts.push(Buffer.from(value));options.streamHandler?.({data:new Data(value),text:decoding.decode(value,{stream:true})})}
      const raw=new Data(Buffer.concat(parts));let data=raw.toUTF8;try{data=JSON.parse(data)}catch{}
      const response={response:{statusCode:r.status,headers:Object.fromEntries(r.headers)},data,rawData:raw};
      options.handler?.(response);return response;
    }catch(e){const r={error:{localizedDescription:String(e.message)}};options.handler?.(r);return r}
  };
  const http={request:send,streamRequest:send};for(const k of ['get','post','put','delete','patch'])http[k]=opt=>send({...typeof opt==='string'?{url:opt}:opt,method:k.toUpperCase()});
  return http;
}
function bob(factories,args,validate=false){
  const options=args.pop(),info=request.legacyInfo;
  const files={exists:p=>fs.existsSync(fileName(p)),read:p=>new Data(fs.readFileSync(fileName(p))),
    write:o=>{fs.writeFileSync(fileName(o.path),o.data.raw);return true},list:p=>fs.readdirSync(fileName(p)),
    isDirectory:p=>fs.statSync(fileName(p)).isDirectory(),mkdir:p=>fs.mkdirSync(fileName(p),{recursive:true}),
    delete:p=>fs.rmSync(fileName(p),{recursive:true,force:true}),move:o=>fs.renameSync(fileName(o.src),fileName(o.dst)),
    copy:o=>fs.copyFileSync(fileName(o.src),fileName(o.dst))};
  Object.assign(globalThis,{$option:options.config,$info:info,$data:dataAPI,$file:files,$http:bobHTTP(),$log:console,
    $env:{version:'1.21.0',appVersion:'1.21.0',manggo:manggo.env},$sandbox:'/data',$this:'/package'});
  const cache={};
  function load(name,parent='main.js'){
    if(name==='crypto-js')return CryptoJS;
    if(name.startsWith('crypto-js/'))return Object.entries(CryptoJS).find(([k])=>k.toLowerCase()===name.slice(10).toLowerCase())?.[1];
    let key=name.startsWith('.')?path.join(path.dirname(parent),name):name.replace(/^\//,'');
    key=[key,key+'.js',key+'.json',key+'/index.js'].find(x=>Object.hasOwn(factories,x));
    if(!key)throw Error('缺少 Bob 模块 '+name);
    if(cache[key])return cache[key].exports;
    const m=cache[key]={exports:{}};factories[key](s=>load(s,key),m,m.exports);return m.exports;
  }
  const entry=load('main.js');
  if(validate)return new Promise((resolve,reject)=>{try{entry.pluginValidate(r=>r?.result?resolve(true):reject(Error(r?.error?.message||'验证失败')))}catch(e){reject(e)}});
  const lang=s=>({zh:'zh-Hans','zh-TW':'zh-Hant'}[s]||s);
  const kind=info.category;
  return new Promise((resolve,reject)=>{
    function converted(r){
      if(r?.error)throw Error(r.error.message||r.error.type||'Bob 服务调用失败');
      const v=r?.result??r;
      if(kind==='ocr'){
        const rows=v.texts?.length?v.texts:(v.regionInfos||[]).flatMap(r=>(r.paragraphInfos||[]).flatMap(p=>p.texts||[]));
        return {text:rows.map(row=>row.text||row).join('\n'),coordinateSystem:'normalized',textRegions:rows.map(row=>({text:row.text||row,polygon:row.boundingBox?.points||[]}))};
      }
      if(kind==='tts'){
        const a=v.audio||v.data||v;
        const remote=a.url||v.url||(typeof a==='string'&&/^https?:/.test(a)?a:null);
        if(remote)return fetch(remote).then(async r=>{if(!r.ok)throw Error('无法读取语音');return Buffer.from(await r.arrayBuffer()).toString('base64')});
        return a?.raw?.toString('base64')||a?.base64||a;
      }
      if(v.content)return {kind:'translation',text:v.content.text||'',format:v.content.format||'plain',thinking:v.thinkInfo?.content||v.thinking||''};
      if(v.toDict){
        const d=v.toDict;return {kind:'dictionary',dictionary:{word:d.word||args[0],
          meanings:(d.parts||[]).map(p=>({partOfSpeech:p.part,translations:p.means})),
          pronunciations:(d.phonetics||[]).map(p=>({label:p.type,phonetic:p.value,...(p.ttsUrl?{audio:{url:p.ttsUrl}}:{})})),
          forms:(d.exchanges||[]).flatMap(e=>(e.words||[]).map(word=>({type:e.name,word})))}};
      }
      return {kind:'translation',text:(v.toParagraphs||[]).join('\n')};
    }
    const finish=r=>{try{resolve(converted(r))}catch(e){reject(e)}};
    const q={text:args[0],from:lang(args[1]),to:lang(args[2]),detectFrom:lang(args[1]),detectTo:lang(args[2]),
      lang:lang(args[1]),image:kind==='ocr'?dataAPI.fromBase64(args[0]):undefined,
      onCompletion:finish,onStream:r=>options.setResult(converted(r))};
    Promise.resolve(entry[kind](q,finish)).then(r=>{if(r!==undefined)finish(r)},reject);
  });
}
