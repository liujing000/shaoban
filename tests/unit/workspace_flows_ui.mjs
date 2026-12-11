import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync('static/js/flows.js','utf8');
const events=[];
const context=vm.createContext({window:{dispatchEvent:e=>events.push(e.type)},Event,currentUserId:()=> 'owner',replyText:()=>'',say(){},note(){},draftFromResponse:()=>({}),emitConfirm:()=>({id:'next'}),emitContinue(){},cleanAssistantText:()=>'',echoUser(){},withTyping:fn=>fn(),api:{memoryCard:async()=>({data:{facts:[],episodes:[]}})},emit:()=>({id:'memory'}),revealEntry(){},friendlyError:()=>({text:'failed'}),debugText:()=>'',errorMessage(){}});
for(const name of ['onRedraft','onDecided','askMemory','showError']){
 const start=source.indexOf((name==='askMemory'?'async ':'')+'function '+name+'(');
 vm.runInContext(source.slice(start,source.indexOf('\n}',start)+2),context);
}
const entry={data:{threadId:'thread',decision:{confirmed:true}}};
for(const run of [()=>context.onRedraft(entry,{data:{}}),()=>context.onDecided(entry,{data:{}}),()=>context.askMemory(),()=>context.showError({},'chat',()=>{})]){
 events.length=0;await run();assert.ok(events.includes('workspace-chat'),'async conversation outcome must reveal chat');
}
console.log('PASS memory, redraft, decision and request errors reveal conversation');
