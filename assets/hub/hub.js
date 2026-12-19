"use strict";
const $=id=>document.getElementById(id),token=document.querySelector("meta[name=qa-token]").content,{t}=QAUI;
let projects=[],loading=false,hasLoaded=false;
async function api(path,data){const r=await fetch(path,{headers:{"X-QA-Token":token,...(data?{"Content-Type":"application/json"}:{})},method:data?"POST":"GET",...(data?{body:JSON.stringify(data)}:{})});const v=await r.json();if(!r.ok)throw Error(QAUI.error(v.error||String(r.status)));return v}
function node(tag,text,cls){const a=document.createElement(tag);if(text!=null)a.textContent=text;if(cls)a.className=cls;return a}
function render(){const q=$("search").value.trim().toLowerCase(),rows=projects.filter(p=>(p.name+" "+p.path+" "+p.id).toLowerCase().includes(q));
 $("total").textContent=projects.length;$("online").textContent=projects.filter(p=>p.running).length;$("offline").textContent=projects.filter(p=>!p.running).length;$("counter").textContent=t("当前列表")+" "+rows.length+" / "+projects.length;
 $("list").replaceChildren();
 for(const p of rows){const card=node("article",null,"panel project-card");const head=node("div",null,"project-head"),icon=node("div","▦","project-icon"),state=node("span",t(p.running?"服务运行中":p.exists?"未启动":"项目路径不存在"),"badge "+(p.running?"passed":p.exists?"":"blocked"));head.append(icon,state);card.append(head,node("h2",p.name),node("p",p.path,"project-path"),node("small",p.id,"project-id"));const b=node("button",t(p.running?"打开看板":"启动项目看板"),p.running?"accent":"");b.disabled=!p.exists;b.onclick=async()=>{b.disabled=true;$("notice").textContent=t("正在验证项目并打开看板…");try{const r=await api("/api/open",{id:p.id});location.assign(QAUI.transfer(r.url))}catch(e){$("notice").textContent=e.message;b.disabled=false}};card.append(b);$("list").append(card)}
 if(hasLoaded&&!rows.length){const empty=node("article",null,"panel hub-empty");empty.append(node("div","◇","empty-icon"),node("h2",t(projects.length?"暂无匹配项目":"尚未注册项目，请在项目目录运行 qa.py init。")));$("list").append(empty)}
}
async function refresh(){if(loading)return;loading=true;$("refresh").disabled=true;$("notice").textContent=t("读取中...");try{projects=await api("/api/projects");hasLoaded=true;render();$("notice").textContent=""}catch(e){$("notice").textContent=e.message}finally{loading=false;$("refresh").disabled=false}}
$("refresh").onclick=refresh;$("search").oninput=render;QAUI.bind(render);refresh();
