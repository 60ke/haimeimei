// Trusted bridge lives in a filesystem- and network-isolated worker process.
const fs = require("node:fs");
const vm = require('node:vm');
const path = require('node:path').posix;
let incoming=Buffer.alloc(0);
const sleepy=new Int32Array(new SharedArrayBuffer(4));
function inputLine(){
  const pieces=[];
  let total=0;
  while(true){
    const end=incoming.indexOf(10);
    if(end>=0){
      pieces.push(incoming.subarray(0,end));incoming=incoming.subarray(end+1);
      return Buffer.concat(pieces).toString('utf8');
    }
    pieces.push(incoming);total+=incoming.length;
    if(total>32*1024*1024)throw Error('宿主消息过大');
    const next=Buffer.allocUnsafe(65536);
    let n;
    try{n=fs.readSync(0,next,0,next.length,null)}
    catch(e){if(e.code!=='EAGAIN')throw e;incoming=Buffer.alloc(0);Atomics.wait(sleepy,0,0,2);continue}
    if(!n)throw Error('宿主连接已关闭');
    incoming=next.subarray(0,n);
  }
}
function send(message){
  const bytes=Buffer.from(JSON.stringify(message)+'\n');
  let offset=0;
  while(offset<bytes.length){
    try{offset+=fs.writeSync(1,bytes,offset,bytes.length-offset)}
    catch(e){if(e.code!=='EAGAIN')throw e;Atomics.wait(sleepy,0,0,2)}
  }
}
async function run() {
  const request=JSON.parse(inputLine());
  const ctx=vm.createContext(Object.create(null),{codeGeneration:{strings:false,wasm:false}});
  ctx.hostLog=(level,message)=>send({kind:'log',level,message:String(message).slice(0,1000)});
  ctx.hostProgress=value=>send({kind:'progress',value:JSON.parse(value)});
  ctx.hostSyncRPC=message=>{send(JSON.parse(message));return inputLine()};
  ctx.hostRPC=async message=>{await Promise.resolve();return ctx.hostSyncRPC(message)};
  ctx.hostEncode=bytes=>Buffer.from(bytes,'latin1').toString('base64');
  ctx.hostDecode=base64=>Buffer.from(base64,'base64').toString('latin1');
  ctx.hostText=bytes=>Buffer.from(bytes,'latin1').toString('utf8');
  const decoders=new Map();
  let decoderCount=0;
  ctx.newDecoder=()=>{if(decoders.size>128)throw Error('同时解码的文本过多');const id=++decoderCount;decoders.set(id,new TextDecoder());return id};
  ctx.decodeChunk=(id,raw,stream)=>{const decoder=decoders.get(id);const out=decoder.decode(Buffer.from(raw,'latin1'),{stream});if(!stream)decoders.delete(id);return out};
  ctx.hostUTF8=text=>Buffer.from(text,'utf8').toString('latin1');
  for (const name of ['URL','URLSearchParams','Blob','File','Event','EventTarget','MessageEvent','Headers','FormData','Request','Response','ReadableStream',
                      'AbortController','AbortSignal','setTimeout','clearTimeout','setInterval','clearInterval']) {
    ctx[name]=globalThis[name];
  }
  ctx.argumentsJSON=JSON.stringify(request.args);
  vm.runInContext(`{
    const rawRPC=hostRPC,encode=hostEncode,decode=hostDecode,utf8=hostUTF8,fromUTF8=hostText;
    const rpc=async request=>{
      const reply=JSON.parse(await rawRPC(JSON.stringify(request)));
      if(reply.error)throw Error(reply.error);
      return reply.value;
    };
    const bytesToString=bytes=>{let result='';for(let i=0;i<bytes.length;i+=8192)result+=String.fromCharCode(...bytes.slice(i,i+8192));return result};
    const fromString=s=>Uint8Array.from(s,c=>c.charCodeAt(0));
    globalThis.btoa=encode;globalThis.atob=decode;
    globalThis.TextDecoder=class{decode(bytes,opts){this.id??=newDecoder();const streaming=Boolean(opts?.stream);const out=decodeChunk(this.id,bytesToString(new Uint8Array(bytes||[])),streaming);if(!streaming)this.id=null;return out}};
    globalThis.TextEncoder=class{encode(s){return fromString(utf8(String(s)))}};

    globalThis.fetchForService=async (url,init={})=>{
      const req=new Request(url,init);
      if(req.signal.aborted)throw Error('请求已取消');
      const body=req.body?encode(bytesToString(new Uint8Array(await req.arrayBuffer()))):null;
      const reply=await rpc({kind:'fetch',url:req.url,method:req.method,headers:Object.fromEntries(req.headers),body});
      let done=false;
      async function read(){
        if(done)return {done:true};
        const data=await rpc({kind:'readResponse',id:reply.id});
        if(!data){done=true;return {done:true}}
        return {done:false,value:fromString(decode(data))};
      }
      const stream=new ReadableStream({async pull(controller){
        if(req.signal.aborted){await rpc({kind:'closeResponse',id:reply.id});controller.error(Error('请求已取消'));return}
        const chunk=await read();if(chunk.done)controller.close();else controller.enqueue(chunk.value);
      },async cancel(){if(!done)await rpc({kind:'closeResponse',id:reply.id});done=true}});
      const hasBody=req.method!=='HEAD' && ![204,205,304].includes(reply.status);
      const response=new Response(hasBody?stream:null,{status:reply.status,statusText:reply.statusText,headers:reply.headers});
      Object.defineProperty(response,'url',{value:reply.url});
      return response;
    };
    if(JSON.parse(argumentsJSON).network)globalThis.fetch=fetchForService;
    if(JSON.parse(argumentsJSON).network)globalThis.WebSocket=class extends EventTarget{
      static CONNECTING=0;static OPEN=1;static CLOSING=2;static CLOSED=3;
      constructor(url,init={}){
        super();this.url=String(url);this.readyState=0;this.binaryType='nodebuffer';
        const opts=typeof init==='string'||Array.isArray(init)?{protocols:init}:init;
        const protocols=typeof opts.protocols==='string'?[opts.protocols]:opts.protocols;
        this.start({url:this.url,protocols,headers:Object.fromEntries(new Headers(opts.headers))});
      }
      emit(type,data={}){
        const event=new Event(type);for(const [k,v] of Object.entries(data))Object.defineProperty(event,k,{value:v});
        this.dispatchEvent(event);if(typeof this['on'+type]==='function')this['on'+type](event);
      }
      async start(opts){
        try{
          const reply=await rpc({kind:'websocket',op:'open',...opts});this.id=reply.id;this.protocol=reply.protocol;
          this.readyState=1;this.emit('open');
          while(this.readyState<3){
            const packet=await rpc({kind:'websocket',op:'poll',id:this.id});
            if(!packet){await new Promise(resolve=>setTimeout(resolve,15));continue}
            if(packet.kind==='close'){this.readyState=3;this.emit('close',{code:packet.code,reason:packet.reason,wasClean:packet.code===1000});break}
            const bytes=packet.binary?fromString(decode(packet.data)):null;
            const data=bytes?(this.binaryType==='blob'?new Blob([bytes]):this.binaryType==='arraybuffer'?bytes.buffer:Buffer.from(bytes)):packet.data;
            this.emit('message',{data});
          }
        }catch(e){this.readyState=3;this.emit('error',{message:e.message});this.emit('close',{code:1006,reason:'',wasClean:false})}
      }
      send(value){
        if(this.readyState!==1)throw Error('WebSocket 未连接');
        const transmit=async()=>{
          const binary=typeof value!=='string';
          const bytes=value instanceof Blob?new Uint8Array(await value.arrayBuffer()):
             ArrayBuffer.isView(value)?new Uint8Array(value.buffer,value.byteOffset,value.byteLength):new Uint8Array(value);
          await rpc({kind:'websocket',op:'send',id:this.id,binary,data:binary?binaryToBase64(bytes):value});
        };
        transmit().catch(e=>this.emit('error',{message:e.message}));
      }
      close(code=1000,reason=''){if(this.readyState!==1)return;this.readyState=2;
        rpc({kind:'websocket',op:'close',id:this.id,code,reason}).catch(e=>this.emit('error',{message:e.message}))}
    };
    globalThis.pluginRead=async path=>fromString(decode(await rpc({kind:'read',path})));
    globalThis.binaryToBase64=bytes=>encode(bytesToString(bytes));
    globalThis.Bun=Object.freeze({file(path,options={}){
      const name=String(path).split('/').pop(),type=String(options.type||'application/octet-stream');
      const sync=message=>{const response=JSON.parse(hostSyncRPC(JSON.stringify(message)));if(response.error)throw Error(response.error);return response.value};
      const blob=()=>new Blob([Buffer.from(sync({kind:'read',path:String(path)}),'base64')],{type});
      return {name,type,get size(){return sync({kind:'fs',op:'stat',path:String(path)}).size},
        exists:async()=>{try{sync({kind:'fs',op:'access',path:String(path)});return true}catch{return false}},
        text:()=>blob().text(),json:async()=>JSON.parse(await blob().text()),
        arrayBuffer:()=>blob().arrayBuffer(),bytes:async()=>new Uint8Array(await blob().arrayBuffer()),
        slice:(...args)=>blob().slice(...args),stream:()=>blob().stream()};
    },write:async(path,content)=>{
      const bytes=typeof content==='string'?new TextEncoder().encode(content):
         content?.arrayBuffer?new Uint8Array(await content.arrayBuffer()):new Uint8Array(content);
      return rpc({kind:'write',path,body:binaryToBase64(bytes)});
    }});
    const toParam=v=>v instanceof ArrayBuffer || ArrayBuffer.isView(v)?{$blob:binaryToBase64(new Uint8Array(v.buffer||v,v.byteOffset||0,v.byteLength))}:v;
    const sqlite=Object.freeze({open:async(path,opts={})=>{
      const id=await rpc({kind:'sqlite',op:'open',path,mode:opts.mode||'readOnly'});
      return {query:async(statement,args=[])=>{
        const rows=await rpc({kind:'sqlite',op:'query',id,statement,args:args.map(toParam)});
        return rows.map(r=>Object.fromEntries(Object.entries(r).map(([k,v])=>[k,v?.$blob!==undefined?fromString(decode(v.$blob)).buffer:v])));
      },execute:(statement,args=[])=>rpc({kind:'sqlite',op:'execute',id,statement,args:args.map(toParam)}),close:()=>rpc({kind:'sqlite',op:'close',id})};
    }});
    const logs={};
    for(const level of ['debug','info','warn','error','log'])logs[level]=(...args)=>hostLog(level,args.map(v=>typeof v==='string'?v:JSON.stringify(v)).join(' '));
    globalThis.console=Object.freeze(logs);
    globalThis.manggo=Object.freeze({sqlite,env:Object.freeze({platform:'linux',arch:'x64',apiVersion:'1.1',
      engine:'Node.js',capabilities:Object.freeze(['runtime.info','runtime.log','translation.structured','translation.pronunciationAudio','service.validate','service.errors','translation.context','translation.glossary','config.shared','sqlite','desktop.openURI','desktop.openPath','desktop.reveal'])}),log:console,
      ServiceError:class extends Error{constructor(type,message,detail){super(message);this.type=type;this.detail=detail}}});
  }`,ctx);
  const safeBuiltins=new Map();
  function builtin(spec) {
    const name=spec.replace(/^node:/,'');
    if(safeBuiltins.has(name))return safeBuiltins.get(name);
    let values;
    if(name==='url'){
      values={URL,URLSearchParams}; const u=require('node:url');
      for(const key of ['fileURLToPath','pathToFileURL'])values[key]=u[key];
    } else if(name==='path'){
      values={...path}; delete values.win32; delete values.posix;values.posix={...values};
    } else if(name==='buffer'){
      values={Buffer};
    } else if(name==='crypto'){
      const crypto=require('node:crypto'); values={};
      for(const key of ['createHash','createHmac','getHashes','randomBytes','randomUUID','timingSafeEqual'])values[key]=crypto[key];
    } else if(name==='fs/promises'||name==='fs'){
      const sync=vm.runInContext(`(()=>{
        const call=message=>{const reply=JSON.parse(hostSyncRPC(JSON.stringify(message)));if(reply.error)throw Error(reply.error);return reply.value};
        const op=(method,path,options={})=>call({kind:'fs',op:method,...options,path:String(path)});
        const asBytes=(data,opt)=>Buffer.isBuffer(data)?data:Buffer.from(data,typeof opt==='string'?opt:opt?.encoding);
        const stats=detail=>({size:detail.size,isDirectory:()=>detail.dir,isFile:()=>!detail.dir,isSymbolicLink:()=>false});
        return {
          readFile(path,opt){const b=Buffer.from(call({kind:'read',path:String(path)}),'base64');const enc=typeof opt==='string'?opt:opt?.encoding;return enc?b.toString(enc):b},
          writeFile(path,data,opt){call({kind:'write',path:String(path),body:asBytes(data,opt).toString('base64')})},
          appendFile(path,data,opt){op('append',path,{data:asBytes(data,opt).toString('base64')})},
          stat(path){return stats(op('stat',path))},
          access(path){op('access',path)},
          readdir(path,opt){const names=op('list',path);return opt?.withFileTypes?names.map(name=>({...stats(op('stat',String(path)+'/'+name)),name})):names},
          mkdir(path,opt){op('mkdir',path,{recursive:!!opt?.recursive})},
          rename(path,target){op('rename',path,{target:String(target)})},
          rm(path,opt){op('remove',path,{force:!!opt?.force,recursive:!!opt?.recursive})},
          rmdir(path){op('remove',path)},
          unlink(path){op('remove',path)},
          copyFile(path,target){this.writeFile(target,this.readFile(path))},
          chmod(path,mode){op('chmod',path,{mode:typeof mode==='string'?parseInt(mode,8):mode})}
        }
      })()`,ctx);
      const api={},callbacks={};
      for(const key of Object.keys(sync)){
        api[key]=async(...args)=>sync[key](...args);
        callbacks[key+'Sync']=(...args)=>sync[key](...args);
        callbacks[key]=(...args)=>{const done=args.pop();api[key](...args).then(value=>done(null,value),err=>done(err))};
      }
      callbacks.existsSync=path=>{try{sync.access(path);return true}catch{return false}};
      values=name==='fs'?{...callbacks,promises:api}:api;
    } else return null;
    const names=Object.keys(values);
    const m=new vm.SyntheticModule(['default',...names],function(){
      this.setExport('default',values);for(const key of names)this.setExport(key,values[key])
    },{context:ctx,identifier:'builtin:'+name});
    safeBuiltins.set(name,m);return m;
  }
  ctx.Buffer=Buffer;
  const modules=new Map();
  function moduleFor(name){
    if(modules.has(name))return modules.get(name);
    if(!Object.hasOwn(request.modules,name))throw Error('缺少插件包内模块 '+name);
    let source=request.modules[name];
    if(name.endsWith('.json')) source='export default JSON.parse('+JSON.stringify(source)+')';
    if(name.endsWith('.cjs')) source='const module={exports:{}};const exports=module.exports;'+source+'\nexport default module.exports';
    const mod=new vm.SourceTextModule(source,{context:ctx,identifier:name,importModuleDynamically:async(spec,parent)=>{
      const child=link(spec,parent);
      if(child.status==='unlinked')await child.link(link);
      if(child.status==='linked')await child.evaluate({timeout:1500});
      return child;
    }});
    modules.set(name,mod);return mod;
  }
  function link(spec,parent){
    const standard=builtin(spec);if(standard)return standard;
    if(spec.startsWith('file:///package/'))spec=decodeURIComponent(new URL(spec).pathname);
    if(spec.startsWith('/package/'))return moduleFor(path.normalize(spec).slice('/package/'.length));
    if(!spec.startsWith('./')&&!spec.startsWith('../'))throw Error('需要插件包内相对模块路径');
    const name=path.normalize(path.join(path.dirname(parent.identifier),spec));
    if(name.startsWith('../'))throw Error('模块路径超出安装包');
    return moduleFor(name);
  }
  const mod=moduleFor(request.entry);await mod.link(link);await mod.evaluate({timeout:1500});
  ctx.plugin=mod.namespace;
  const result=await vm.runInContext(`(async()=>{
    const a=JSON.parse(argumentsJSON);
    const getEntry=name=>plugin[name] || plugin.default?.[name];
    const ops=[];
    const host={...manggo};
    if(a.kind==='action' && a.phase==='run')
      for(const id of ['copyToClipboard','replaceSelectedText','openWithDefaultBrowser'])
        host[id]=value=>{ops.push({action:id,value:String(value)});};
    if(a.kind==='action' && a.phase==='run'){
      for(const [method,permission] of Object.entries({openURI:'desktop.openURI',openPath:'desktop.openPath',revealFile:'desktop.reveal'})){
        if(a.desktopPermissions.includes(permission))host[method]=value=>{ops.push({action:method,value:String(value)})};
      }
    }
    let text='',snapshot;
    const setResult=value=>{if(typeof value==='string' && ['translation','ocr'].includes(a.kind))text+=value;
                             else if(value?.kind==='translation')snapshot={...snapshot,...value};else snapshot=value; if(a.progress && a.kind==='translation')hostProgress(JSON.stringify(typeof value==='string'?{delta:value}:{snapshot})); if(text.length>1048576)throw Error('插件文本过长')};
    const options={config:a.config, sharedConfig:a.sharedConfig, detect:a.from||'',
      query:Object.freeze({text:a.text,originalText:a.originalText??a.text,from:a.from,to:a.to,detectFrom:a.from,detectTo:a.to}),
      glossary:Object.freeze({getTerms:()=>Object.freeze(a.glossary.map(t=>Object.freeze(t)))}),image:a.image,
      signal:new AbortController().signal,setResult,
      utils:Object.freeze({setResult,fetch:fetchForService,osType:'Linux',cacheDir:'/data',pluginDir:'/package',
          readBinaryFile:async p=>Array.from(await pluginRead(p)),readTextFile:async p=>new TextDecoder().decode(await pluginRead(p)).replace(/^\\uFEFF/,'')})};
    if(a.phase!=='precheck')options.manggo=host;
    if(a.phase==='validate'){
      const validate=getEntry(a.validate);
      if(typeof validate!=='function')return {available:false};
      const result=await validate(options);
      if(result!==true && result?.result!==true)throw Error(result?.error?.message||'插件配置验证失败');
      return {available:true};
    }
    if(a.phase==='precheck')return !a.precheck||await getEntry(a.precheck)(a.text,options)===true;
    const fn=getEntry(a.entry);if(typeof fn!=='function')throw Error('缺少服务入口');
    const params=a.kind==='translation'?[a.text,a.from,a.to]:a.kind==='ocr'?[a.base64,a.language]:
       a.kind==='speech'?[a.text,a.language]:a.kind==='wordbook'?[a.request]:[a.text];
    const value=await fn(...params,options);
    if(a.kind==='action')return ops;
    if(a.kind==='wordbook'){
      if(value===false||value?.success===false||value?.ok===false||value?.error)throw Error(value?.message||value?.error?.message||value?.error||'生词本操作失败');
      return {success:true,message:value?.message||''};
    }
    if(a.kind==='speech'){
      const v=value??snapshot;
      const data=v?.audio??v?.bytes??v?.base64??v;
      const b64=typeof data==='string'?data.replace(/^data:[^,]+;base64,/, ''):
        binaryToBase64(data instanceof ArrayBuffer ? new Uint8Array(data):ArrayBuffer.isView(data)||Array.isArray(data)?data:Object.values(data||{}));
      if(!b64.length)throw Error('语音结果为空');
      return {base64:b64,format:v?.format||a.config.responseFormat||'mp3'};
    }
    const result=value?.kind==='translation'?{...snapshot,...value}:value!=null && typeof value==='object'?value:snapshot??(text||value);
    if(a.kind==='ocr')return typeof result==='string'?{text:result}:result;
    if(a.progress && result && typeof result==='object')hostProgress(JSON.stringify({snapshot:result}));
    if(typeof result==='string' && result.length)return result;
    if(result?.kind==='translation')return result.text;
    if(result?.kind==='dictionary' && result.dictionary){
       const d=result.dictionary,lines=[d.word||a.text,...(d.tags||[])];
       for(const p of d.pronunciations||[])lines.push([p.label,p.phonetic].filter(Boolean).join(' '));
       for(const m of d.meanings||[])lines.push(m.partOfSpeech,...(m.translations||[]),...(m.definitions||[]),...(m.extendedDefinitions||[]),...(m.examples||[]),...(m.synonyms||[]),...(m.antonyms||[]),...(m.tags||[]));
       for(const f of d.forms||[])lines.push([f.type,f.word].filter(Boolean).join(' '));
       for(const p of d.properties||[])lines.push([p.label||p.key,p.value].filter(Boolean).join(' '));
       return lines.filter(v=>typeof v==='string'&&v.length).join('\\n');
    }
    throw Error('插件返回值与服务声明不符');
  })()`,ctx,{timeout:1500});
  send({kind:'result',value:result});
}
run().catch(err=>send({kind:'error',message:String(err.message||err).slice(0,1000)}));
