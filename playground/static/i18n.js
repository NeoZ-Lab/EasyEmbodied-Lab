/* The source strings also belong to experiments and saved traces. Only the DOM's
   text layer is translated. No sensor, control or exported field is rewritten. */
function initI18n(...dictionaries){
  const dict=Object.assign(Object.create(null),...dictionaries);
  const CJK=/[\u3400-\u9fff]/, slot=/\{(\d+)\}/g, patterns=[];
  const esc=v=>v.replace(/[.*+?^$()|[\]\\{}]/g,"\\$&");
  for(const [key,en] of Object.entries(dict)){
    const fields=[],parts=key.split(/\{\d+\}/);
    if(parts.length<2)continue;
    key.replace(slot,(_,n)=>{fields.push(Number(n))});
    const anchor=parts.reduce((a,b)=>a.length>b.length?a:b);
    if(!anchor)continue;
    patterns.push({fields,en,anchor,weight:parts.join("").length,re:new RegExp("^"+parts.map(esc).join("(.+?)")+"$","s")});
  }
  patterns.sort((a,b)=>b.weight-a.weight);
  const cache=new Map();
  function lookup(s,depth=0){
    if(!s||!CJK.test(s)||depth>4)return s;
    if(Object.hasOwn(dict,s))return dict[s];
    if(cache.has(s))return cache.get(s);
    let res=s;
    if(s.length<=1200)for(const {re,fields,en,anchor} of patterns){
      if(!s.includes(anchor))continue;
      const m=s.match(re);
      if(!m)continue;
      res=en.replace(slot,(_,n)=>lookup(m[fields.indexOf(Number(n))+1]||"",depth+1));
      break;
    }
    if(cache.size>4000)cache.clear();
    cache.set(s,res);
    return res;
  }
  const saved=new WeakMap(), attrs=["aria-label","aria-description","aria-valuetext","alt","title","placeholder","label"];
  const ignored="script,style,noscript,pre,textarea,code,[translate=no],#lang";
  let lang="en";
  const pref="easyembodied.lang.v1";
  try{lang=localStorage.getItem(pref)==="zh"?"zh":"en"}catch{}
  const query=new URLSearchParams(location.search).get("lang");
  if(["zh","en"].includes(query))lang=query;
  const button=document.querySelector("#lang");
  function patch(node,key,value){
    if(!value)return;
    const history=saved.get(node)||{};
    const previous=history[key];
    const raw=previous&&previous.output===value?previous.source:value;
    if(!CJK.test(raw))return;
    const core=raw.trim();
    const output=lang==="zh"?raw:raw.replace(core,()=>lookup(core));
    if(lang==="zh")delete history[key];else history[key]={source:raw,output};
    if(Object.keys(history).length)saved.set(node,history);else saved.delete(node);
    if(value===output)return;
    if(!key)node.nodeValue=output;else node.setAttribute(key,output);
  }
  function visit(node){
    if(node.nodeType===3){patch(node,"",node.nodeValue);return}
    if(node.nodeType!==1||node.matches(ignored))return;
    for(const name of attrs)if(node.hasAttribute(name))patch(node,name,node.getAttribute(name));
    for(let n=node.firstChild;n;n=n.nextSibling)visit(n);
  }
  const observer=new MutationObserver(records=>{
    for(const r of records){
      const el=r.target.nodeType===1?r.target:r.target.parentElement;
      if(!el||!el.isConnected||el.closest(ignored))continue;
      if(r.type==="childList"){
        for(const n of r.addedNodes)if(n.isConnected)visit(n);
      }else if(r.type==="attributes")patch(el,r.attributeName,el.getAttribute(r.attributeName));
      else visit(r.target);
    }
  });
  const translate=s=>lang==="en"?lookup(s):s;
  document.labText=translate;
  function apply(){
    observer.disconnect();
    document.documentElement.lang=lang==="en"?"en":"zh-CN";
    if(button){
      button.textContent=lang==="en"?"中文":"EN";
      button.setAttribute("aria-label",lang==="en"?"切换到中文":"Switch to English");
      button.title=lang==="en"?"切换到中文":"Switch to English";
    }
    visit(document.documentElement);
    if(lang==="en")observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributeFilter:attrs});
    document.dispatchEvent(new CustomEvent("lab-language",{detail:lang}));
  }
  if(button)button.onclick=()=>{
    lang=lang==="en"?"zh":"en";
    try{localStorage.setItem(pref,lang)}catch{}
    if(query){
      try{const url=new URL(location.href);url.searchParams.set("lang",lang);history.replaceState(history.state,"",url)}catch{}
    }
    apply();
  };
  apply();
  return {get language(){return lang},translate};
}
export {initI18n};
